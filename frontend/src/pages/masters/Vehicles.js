import React, { useState, useEffect } from "react";
import {
  Table,
  Button,
  Drawer,
  Form,
  Input,
  InputNumber,
  Select,
  DatePicker,
  Switch,
  Tabs,
  Space,
  Popconfirm,
  Tag,
  message,
} from "antd";
import {
  PlusOutlined,
  EditOutlined,
  DeleteOutlined,
  UploadOutlined,
  SwapOutlined,
  FileProtectOutlined,
  StopOutlined,
} from "@ant-design/icons";
import dayjs from "dayjs";
import {
  createVehicle,
  updateVehicle,
  deleteVehicle,
  createPairing,
  updatePairing,
  deletePairing,
  bulkCreateVehicles,
} from "../../api/fleet";
import { fetchAllPages } from "../../api/pagination";
import { errorText } from "../../api/core";
import { useAccess } from "../../context/AuthContext";
import CsvUploadModal from "../../components/CsvUploadModal";
import DepartmentTransferModal from "../../components/DepartmentTransferModal";
import RetireModal from "../../components/RetireModal";
import AssetDocumentsModal from "../../components/AssetDocumentsModal";
import { colors } from "../../theme";
import useUnsavedWarning from "../../hooks/useUnsavedWarning";

const CSV_COLUMNS = [
  {
    key: "vehicle_type",
    label: "Vehicle Type",
    required: true,
    hint: "truck or trailer",
  },
  { key: "reg_no", label: "Reg No", required: true, hint: "e.g. A 12345" },
  { key: "make", label: "Make", required: true, hint: "exact make name" },
  { key: "config", label: "Config", required: true, hint: "exact config name" },
  {
    key: "sub_type",
    label: "Sub Type",
    hint: "exact sub type name (optional)",
  },
  { key: "year", label: "Year", required: true, hint: "e.g. 2020" },
  { key: "opal_certified", label: "OPAL Certified", hint: "true / false" },
  { key: "department", label: "Department", hint: "Blank = default department" },
  { key: "owner_name", label: "Owner/Driver", hint: "optional; departments with owner details on" },
  { key: "owner_phone", label: "Phone Number", hint: "optional, e.g. +968 9123 4567" },
];

const CSV_NOTE =
  "A Reg No that already exists is not created again: its Owner/Driver and Phone Number are " +
  "filled in or changed from the file (blank cells leave them as they are). Other columns are ignored for it.";

const { Option } = Select;

const Vehicles = () => {
  const { canEdit, canAccessOperations, defaultDepartmentId, isAdmin } = useAccess();
  const [showRetired, setShowRetired] = useState(false);
  const [retiring, setRetiring] = useState(null);
  const [departments, setDepartments] = useState([]);
  const [departmentFilter, setDepartmentFilter] = useState(null);
  const [transferring, setTransferring] = useState(null);
  const [documentsFor, setDocumentsFor] = useState(null);
  const [vehicles, setVehicles] = useState([]);
  const [makes, setMakes] = useState([]);
  const [configs, setConfigs] = useState([]);
  const [subTypes, setSubTypes] = useState([]);
  const [pairings, setPairings] = useState([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState("trucks");

  // Vehicle drawer
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editing, setEditing] = useState(null);
  const [saving, setSaving] = useState(false);
  const [formType, setFormType] = useState("truck");
  const [form] = Form.useForm();

  const [uploadOpen, setUploadOpen] = useState(false);

  // Pairing drawer
  const [pairingDrawerOpen, setPairingDrawerOpen] = useState(false);
  const [editingPairing, setEditingPairing] = useState(null);
  const [pairingSaving, setPairingSaving] = useState(false);
  const [pairingForm] = Form.useForm();

  useUnsavedWarning(drawerOpen || pairingDrawerOpen);

  const load = async () => {
    setLoading(true);
    try {
      // Pairings are operations data — documents-only users don't load them
      const [v, m, c, s, p, d] = await Promise.all([
        fetchAllPages("/fleet/vehicles/"),
        fetchAllPages("/fleet/makes/"),
        fetchAllPages("/fleet/configs/"),
        fetchAllPages("/fleet/subtypes/"),
        canAccessOperations ? fetchAllPages("/fleet/pairings/") : [],
        fetchAllPages("/core/departments/"),
      ]);
      setVehicles(v);
      setMakes(m);
      setConfigs(c);
      setSubTypes(s);
      setPairings(p);
      setDepartments(d);
    } catch {
      message.error("Failed to load data");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []); // eslint-disable-line

  // Retired vehicles stay on file but are hidden unless asked for
  const inDepartment = (v) => (!departmentFilter || v.department === departmentFilter)
    && (showRetired || !v.retired_on);
  const trucks = vehicles.filter((v) => v.type === "truck" && inDepartment(v));
  const trailers = vehicles.filter((v) => v.type === "trailer" && inDepartment(v));
  const retiredCount = vehicles.filter((v) => v.retired_on).length;
  // Pairings are an operations record — only in-service vehicles in departments that log operations
  const opTrucks = trucks.filter((v) => v.department_logs_operations && !v.retired_on);
  const opTrailers = trailers.filter((v) => v.department_logs_operations && !v.retired_on);

  // Owner/Driver columns: shown when the department on screen (or any of them) records owner details
  const ownerDetailsOn = departmentFilter
    ? !!departments.find((d) => d.id === departmentFilter)?.owner_details
    : departments.some((d) => d.owner_details);
  const formDepartment = Form.useWatch("department", form);
  const formOwnerDetails = !!departments.find((d) => d.id === formDepartment)?.owner_details;

  // Filtered lookup options by selected vehicle type
  const filteredMakes = makes.filter((m) => m.vehicle_type === formType);
  const filteredConfigs = configs.filter((c) => c.vehicle_type === formType);
  const filteredSubTypes = subTypes.filter((s) => s.vehicle_type === formType);

  // --- Vehicle drawer ---
  const openDrawer = (record = null, defaultType = "truck") => {
    const type = record?.type || defaultType;
    setFormType(type);
    setEditing(record);
    form.resetFields();
    form.setFieldsValue(
      record
        ? { ...record }
        : { type, department: defaultDepartmentId ?? departments.find((d) => d.is_default)?.id },
    );
    setDrawerOpen(true);
  };

  const closeDrawer = () => {
    setDrawerOpen(false);
    setEditing(null);
    form.resetFields();
  };

  const handleTypeChange = (val) => {
    setFormType(val);
    form.setFieldsValue({
      make: undefined,
      config: undefined,
      sub_type: undefined,
    });
  };

  // This sends the data to the backend.
  const handleSave = async (values) => {
    setSaving(true);
    try {
      if (formOwnerDetails) {
        values = { ...values, owner_name: values.owner_name ?? "", owner_phone: values.owner_phone ?? "" };
      }
      if (editing) {
        await updateVehicle(editing.id, values);
      } else {
        await createVehicle(values);
      }
      message.success("Saved");
      closeDrawer();
      load();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (id) => {
    try {
      await deleteVehicle(id);
      message.success("Deleted");
      load();
    } catch (err) {
      message.error(errorText(err, "Cannot delete — vehicle may be in use"), 8);
    }
  };

  // --- Pairing drawer ---
  const openPairingDrawer = (record = null) => {
    setEditingPairing(record);
    pairingForm.resetFields();
    if (record) {
      pairingForm.setFieldsValue({
        truck: record.truck,
        trailer: record.trailer,
        paired_date: record.paired_date ? dayjs(record.paired_date) : null,
        unpaired_date: record.unpaired_date
          ? dayjs(record.unpaired_date)
          : null,
      });
    }
    setPairingDrawerOpen(true);
  };

  const closePairingDrawer = () => {
    setPairingDrawerOpen(false);
    setEditingPairing(null);
    pairingForm.resetFields();
  };

  const handlePairingDelete = async (id) => {
    try {
      await deletePairing(id);
      message.success("Pairing deleted");
      load();
    } catch {
      message.error("Failed to delete pairing");
    }
  };

  const handlePairingSave = async (values) => {
    setPairingSaving(true);
    try {
      const payload = {
        ...values,
        paired_date: values.paired_date?.format("YYYY-MM-DD"),
        unpaired_date: values.unpaired_date?.format("YYYY-MM-DD") || null,
      };
      if (editingPairing) {
        await updatePairing(editingPairing.id, payload);
      } else {
        await createPairing(payload);
      }
      message.success("Saved");
      closePairingDrawer();
      load();
    } catch (err) {
      message.error(errorText(err));
    } finally {
      setPairingSaving(false);
    }
  };

  // A truck's documents are shown with its currently paired trailer
  const openDocuments = (record) => {
    const pairing = pairings.find((p) => p.is_active && (p.truck === record.id || p.trailer === record.id));
    const ids = pairing ? [pairing.truck, pairing.trailer] : [record.id];
    const title = pairing ? `${pairing.truck_reg} + ${pairing.trailer_reg} — Documents` : `${record.reg_no} — Documents`;
    setDocumentsFor({ title, assets: { vehicles: ids } });
  };

  // --- Columns ---
  const vehicleColumns = [
    {
      title: "Reg No",
      dataIndex: "reg_no",
      key: "reg_no",
      sorter: (a, b) => (a.reg_no || "").localeCompare(b.reg_no || ""),
      render: (t, r) => (
        <span
          style={{
            color: r.retired_on ? colors.textSecondary : colors.textPrimary,
            fontWeight: 600,
            fontFamily: "monospace",
          }}
        >
          {t}
          {r.retired_on && (
            <Tag style={{ marginLeft: 6, fontFamily: "inherit" }} title={r.retired_reason || undefined}>
              Retired {dayjs(r.retired_on).format("DD/MM/YYYY")}
            </Tag>
          )}
        </span>
      ),
    },
    {
      title: "Make",
      dataIndex: "make_name",
      key: "make_name",
      sorter: (a, b) => (a.make_name || "").localeCompare(b.make_name || ""),
    },
    {
      title: "Config",
      dataIndex: "config_name",
      key: "config_name",
      sorter: (a, b) =>
        (a.config_name || "").localeCompare(b.config_name || ""),
    },
    {
      title: "Sub Type",
      dataIndex: "sub_type_name",
      key: "sub_type_name",
      sorter: (a, b) =>
        (a.sub_type_name || "").localeCompare(b.sub_type_name || ""),
      render: (t) =>
        t || <span style={{ color: colors.textSecondary }}>—</span>,
    },
    {
      title: "Year",
      dataIndex: "year",
      key: "year",
      width: 70,
      sorter: (a, b) => (a.year || 0) - (b.year || 0),
    },
    {
      title: "OPAL",
      dataIndex: "opal_certified",
      key: "opal_certified",
      width: 70,
      render: (v) => (v ? <Tag color="gold">OPAL</Tag> : null),
    },
    {
      title: "Department",
      dataIndex: "department_name",
      key: "department_name",
      sorter: (a, b) =>
        (a.department_name || "").localeCompare(b.department_name || ""),
      render: (t, r) => (
        <span style={{ color: r.department_logs_operations ? colors.textPrimary : colors.textSecondary }}>
          {t}
          {!r.department_logs_operations && <Tag style={{ marginLeft: 6 }}>Docs only</Tag>}
        </span>
      ),
    },
    ...(ownerDetailsOn ? [
      {
        title: "Owner/Driver",
        dataIndex: "owner_name",
        key: "owner_name",
        sorter: (a, b) => (a.owner_name || "").localeCompare(b.owner_name || ""),
        render: (t, r) => (r.department_owner_details && t) || <span style={{ color: colors.textSecondary }}>—</span>,
      },
      {
        title: "Phone Number",
        dataIndex: "owner_phone",
        key: "owner_phone",
        render: (t, r) => (r.department_owner_details && t) || <span style={{ color: colors.textSecondary }}>—</span>,
      },
    ] : []),
    {
      title: "",
      key: "actions",
      width: canEdit ? (isAdmin ? 170 : 140) : 80,
      render: (_, record) => (
        <Space>
          <Button
            type="text"
            size="small"
            icon={<FileProtectOutlined />}
            title="Documents"
            onClick={() => openDocuments(record)}
          />
          {isAdmin && (
            <Button
              type="text"
              size="small"
              icon={<StopOutlined />}
              title={record.retired_on ? "Reinstate" : "Retire (sold / scrapped)"}
              onClick={() => setRetiring(record)}
            />
          )}
          <Button
            type="text"
            size="small"
            icon={<SwapOutlined />}
            title="Department & transfers"
            onClick={() => setTransferring(record)}
          />
          {canEdit && (
            <>
              <Button
                type="text"
                size="small"
                icon={<EditOutlined />}
                onClick={() => openDrawer(record)}
              />
              <Popconfirm
                title="Delete this vehicle?"
                onConfirm={() => handleDelete(record.id)}
                okText="Delete"
                okButtonProps={{ danger: true }}
              >
                <Button type="text" size="small" danger icon={<DeleteOutlined />} />
              </Popconfirm>
            </>
          )}
        </Space>
      ),
    },
  ];

  const pairingColumns = [
    {
      title: "Truck",
      dataIndex: "truck_reg",
      key: "truck_reg",
      sorter: (a, b) => (a.truck_reg || "").localeCompare(b.truck_reg || ""),
      render: (t) => (
        <span
          style={{
            color: colors.textPrimary,
            fontWeight: 600,
            fontFamily: "monospace",
          }}
        >
          {t}
        </span>
      ),
    },
    {
      title: "Trailer",
      dataIndex: "trailer_reg",
      key: "trailer_reg",
      sorter: (a, b) =>
        (a.trailer_reg || "").localeCompare(b.trailer_reg || ""),
      render: (t) => <span style={{ fontFamily: "monospace" }}>{t}</span>,
    },
    {
      title: "Paired Date",
      dataIndex: "paired_date",
      key: "paired_date",
      sorter: (a, b) =>
        (a.paired_date || "").localeCompare(b.paired_date || ""),
    },
    {
      title: "Unpaired Date",
      dataIndex: "unpaired_date",
      key: "unpaired_date",
      sorter: (a, b) =>
        (a.unpaired_date || "").localeCompare(b.unpaired_date || ""),
      render: (v) =>
        v || <span style={{ color: colors.textSecondary }}>—</span>,
    },
    {
      title: "Status",
      dataIndex: "is_active",
      key: "is_active",
      sorter: (a, b) =>
        a.is_active === b.is_active ? 0 : a.is_active ? -1 : 1,
      render: (v) => (
        <Tag color={v ? "green" : "default"}>{v ? "Active" : "Closed"}</Tag>
      ),
    },
    {
      title: "",
      key: "actions",
      width: 80,
      render: (_, record) => canEdit && (
        <Space size={0}>
          <Button
            type="text"
            size="small"
            icon={<EditOutlined />}
            onClick={() => openPairingDrawer(record)}
          />
          <Popconfirm
            title="Delete this pairing?"
            onConfirm={() => handlePairingDelete(record.id)}
            okText="Delete"
            okButtonProps={{ danger: true }}
          >
            <Button type="text" size="small" danger icon={<DeleteOutlined />} />
          </Popconfirm>
        </Space>
      ),
    },
  ];

  const tabItems = [
    {
      key: "trucks",
      label: `Trucks (${trucks.length})`,
      children: (
        <Table
          columns={vehicleColumns}
          dataSource={trucks}
          rowKey="id"
          loading={loading}
          size="small"
          pagination={{ pageSize: 30, showTotal: t => `${t} trucks`, showSizeChanger: false }}
        />
      ),
    },
    {
      key: "trailers",
      label: `Trailers (${trailers.length})`,
      children: (
        <Table
          columns={vehicleColumns}
          dataSource={trailers}
          rowKey="id"
          loading={loading}
          size="small"
          pagination={{ pageSize: 30, showTotal: t => `${t} trailers`, showSizeChanger: false }}
        />
      ),
    },
    canAccessOperations && {
      key: "pairings",
      label: `Pairings (${pairings.filter((p) => p.is_active).length} active)`,
      children: (
        <Table
          columns={pairingColumns}
          dataSource={pairings}
          rowKey="id"
          loading={loading}
          size="small"
          pagination={{ pageSize: 30, showTotal: t => `${t} pairings`, showSizeChanger: false }}
        />
      ),
    },
  ].filter(Boolean);

  const handleBulkUpload = async (rows) => {
    const res = await bulkCreateVehicles(rows);
    load();
    return res.data;
  };

  return (
    <>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 16,
        }}
      >
        <span
          style={{
            color: colors.textPrimary,
            fontSize: 15,
            fontWeight: 700,
            letterSpacing: "0.05em",
          }}
        >
          VEHICLES
        </span>
        <Space>
          {activeTab !== "pairings" && retiredCount > 0 && (
            <Space size={6}>
              <Switch size="small" checked={showRetired} onChange={setShowRetired} />
              <span style={{ color: colors.textSecondary, fontSize: 12 }}>
                Show retired ({retiredCount})
              </span>
            </Space>
          )}
          {activeTab !== "pairings" && departments.length > 1 && (
            <Select
              allowClear
              placeholder="All departments"
              value={departmentFilter}
              onChange={setDepartmentFilter}
              style={{ minWidth: 180 }}
            >
              {departments.map((d) => (
                <Option key={d.id} value={d.id}>
                  {d.name}
                </Option>
              ))}
            </Select>
          )}
          {canEdit && activeTab !== "pairings" && (
            <Button
              icon={<UploadOutlined />}
              onClick={() => setUploadOpen(true)}
            >
              Upload CSV
            </Button>
          )}
          {!canEdit ? null : activeTab === "pairings" ? (
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() => openPairingDrawer()}
            >
              Add Pairing
            </Button>
          ) : (
            <Button
              type="primary"
              icon={<PlusOutlined />}
              onClick={() =>
                openDrawer(null, activeTab === "trucks" ? "truck" : "trailer")
              }
            >
              Add {activeTab === "trucks" ? "Truck" : "Trailer"}
            </Button>
          )}
        </Space>
      </div>

      <Tabs activeKey={activeTab} onChange={setActiveTab} items={tabItems} />

      <CsvUploadModal
        title="Upload Vehicles"
        columns={CSV_COLUMNS}
        note={CSV_NOTE}
        onUpload={handleBulkUpload}
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
      />

      {/* Vehicle Drawer */}
      <Drawer
        title={
          editing
            ? "Edit Vehicle"
            : `Add ${formType === "truck" ? "Truck" : "Trailer"}`
        }
        open={drawerOpen}
        onClose={closeDrawer}
        width={440}
        footer={
          <div style={{ textAlign: "right" }}>
            <Space>
              <Button onClick={closeDrawer}>Cancel</Button>
              <Button
                type="primary"
                loading={saving}
                onClick={() => form.submit()}
              >
                Save
              </Button>
            </Space>
          </div>
        }
      >
        <Form form={form} layout="vertical" onFinish={handleSave}>
          <Form.Item name="type" label="Type" rules={[{ required: true }]}>
            <Select onChange={handleTypeChange}>
              <Option value="truck">Truck</Option>
              <Option value="trailer">Trailer</Option>
            </Select>
          </Form.Item>
          <Form.Item
            name="reg_no"
            label="Registration No"
            rules={[{ required: true, message: "Required" }]}
          >
            <Input placeholder="e.g. A 12345" />
          </Form.Item>
          <Form.Item
            name="make"
            label="Make"
            rules={[{ required: true, message: "Required" }]}
          >
            <Select
              showSearch
              optionFilterProp="children"
              placeholder="Select make"
            >
              {filteredMakes.map((m) => (
                <Option key={m.id} value={m.id}>
                  {m.name}
                </Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item
            name="config"
            label="Config"
            rules={[{ required: true, message: "Required" }]}
          >
            <Select
              showSearch
              optionFilterProp="children"
              placeholder="Select config"
            >
              {filteredConfigs.map((c) => (
                <Option key={c.id} value={c.id}>
                  {c.name}
                </Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item name="sub_type" label="Sub Type">
            <Select
              showSearch
              optionFilterProp="children"
              placeholder="Select sub type"
              allowClear
            >
              {filteredSubTypes.map((s) => (
                <Option key={s.id} value={s.id}>
                  {s.name}
                </Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item
            name="year"
            label="Year"
            rules={[{ required: true, message: "Required" }]}
          >
            <InputNumber
              min={1990}
              max={2030}
              style={{ width: "100%" }}
              placeholder="e.g. 2020"
            />
          </Form.Item>
          <Form.Item
            name="opal_certified"
            label="OPAL Certified"
            valuePropName="checked"
          >
            <Switch />
          </Form.Item>
          <Form.Item
            name="department"
            label="Department"
            rules={[{ required: true, message: "Required" }]}
            extra={editing ? "Use the transfer button to move departments — it keeps the history." : null}
          >
            <Select placeholder="Select department" disabled={!!editing}>
              {departments
                .filter((d) => d.is_active || d.id === editing?.department)
                .map((d) => (
                  <Option key={d.id} value={d.id}>
                    {d.name}
                  </Option>
                ))}
            </Select>
          </Form.Item>
          {formOwnerDetails && (
            <>
              <Form.Item name="owner_name" label="Owner/Driver" extra="Optional — can be added later.">
                <Input placeholder="e.g. Al Noor Transport / Ahmed Al Balushi" maxLength={150} />
              </Form.Item>
              <Form.Item name="owner_phone" label="Phone Number">
                <Input placeholder="e.g. +968 9123 4567" maxLength={30} />
              </Form.Item>
            </>
          )}
        </Form>
      </Drawer>

      <AssetDocumentsModal
        open={!!documentsFor}
        title={documentsFor?.title}
        assets={documentsFor?.assets}
        onClose={() => setDocumentsFor(null)}
      />

      <DepartmentTransferModal
        kind="vehicle"
        asset={transferring}
        departments={departments}
        canEdit={canEdit}
        onClose={() => setTransferring(null)}
        onTransferred={() => {
          setTransferring(null);
          load();
        }}
      />

      <RetireModal
        kind="vehicle"
        asset={retiring}
        onClose={() => setRetiring(null)}
        onDone={() => {
          setRetiring(null);
          load();
        }}
      />

      {/* Pairing Drawer */}
      <Drawer
        title={editingPairing ? "Edit Pairing" : "New Pairing"}
        open={pairingDrawerOpen}
        onClose={closePairingDrawer}
        width={440}
        footer={
          <div style={{ textAlign: "right" }}>
            <Space>
              <Button onClick={closePairingDrawer}>Cancel</Button>
              <Button
                type="primary"
                loading={pairingSaving}
                onClick={() => pairingForm.submit()}
              >
                Save
              </Button>
            </Space>
          </div>
        }
      >
        <Form form={pairingForm} layout="vertical" onFinish={handlePairingSave}>
          <Form.Item
            name="truck"
            label="Truck"
            rules={[{ required: true, message: "Required" }]}
          >
            <Select
              showSearch
              optionFilterProp="children"
              placeholder="Select truck"
            >
              {opTrucks.map((t) => (
                <Option key={t.id} value={t.id}>
                  {t.reg_no}
                </Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item
            name="trailer"
            label="Trailer"
            rules={[{ required: true, message: "Required" }]}
          >
            <Select
              showSearch
              optionFilterProp="children"
              placeholder="Select trailer"
            >
              {opTrailers.map((t) => (
                <Option key={t.id} value={t.id}>
                  {t.reg_no}
                </Option>
              ))}
            </Select>
          </Form.Item>
          <Form.Item
            name="paired_date"
            label="Paired Date"
            rules={[{ required: true, message: "Required" }]}
          >
            <DatePicker style={{ width: "100%" }} format="DD/MM/YYYY" />
          </Form.Item>
          <Form.Item name="unpaired_date" label="Unpaired Date">
            <DatePicker
              style={{ width: "100%" }}
              placeholder="Leave blank if still active"
              format="DD/MM/YYYY"
            />
          </Form.Item>
        </Form>
      </Drawer>
    </>
  );
};

export default Vehicles;
