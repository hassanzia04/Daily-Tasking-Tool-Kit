import React, { useState, useEffect } from "react";
import { Layout, Typography, Space, Button, Dropdown, Tooltip, Modal, Form, Input, Tag, Badge, message } from "antd";
import {
  CarOutlined,
  TeamOutlined,
  ProjectOutlined,
  ToolOutlined,
  FileTextOutlined,
  ScheduleOutlined,
  UserOutlined,
  LogoutOutlined,
  DownOutlined,
  BarChartOutlined,
  LockOutlined,
  SettingOutlined,
  ApartmentOutlined,
  FileProtectOutlined,
  InboxOutlined,
  FolderOpenOutlined,
  SafetyCertificateOutlined,
  AuditOutlined,
  DashboardOutlined,
} from "@ant-design/icons";
import { useNavigate, useLocation, Outlet } from "react-router-dom";
import { useAuth, useAccess } from "../context/AuthContext";
import { colors } from "../theme";
import api from "../api/axios";

const { Header, Content, Footer } = Layout;
const { Text } = Typography;

// ops: true → only for users whose departments log operations
const mastersItems = [
  { key: "/masters/vehicles", icon: <CarOutlined />, label: "Vehicles" },
  { key: "/masters/drivers", icon: <TeamOutlined />, label: "Drivers" },
  { key: "/masters/departments", icon: <ApartmentOutlined />, label: "Departments" },
  { key: "/masters/document-types", icon: <FileProtectOutlined />, label: "Document Types" },
  { key: "/masters/customers", icon: <ProjectOutlined />, label: "Customers", ops: true },
  {
    key: "/masters/projects",
    icon: <FileTextOutlined />,
    label: "Projects & Routes",
    ops: true,
  },
  {
    key: "/masters/subcontractors",
    icon: <TeamOutlined />,
    label: "Subcontractors",
    ops: true,
  },
  { key: "/masters/workshops", icon: <ToolOutlined />, label: "Workshops", ops: true },
  {
    key: "/masters/nationalities",
    icon: <TeamOutlined />,
    label: "Nationalities",
  },
  {
    key: "/masters/configs",
    icon: <ScheduleOutlined />,
    label: "Vehicle Types",
  },
];

const documentsItems = [
  { key: "/documents/compliance", icon: <SafetyCertificateOutlined />, label: "Compliance" },
  { key: "/documents/inbox", icon: <InboxOutlined />, label: "Inbox" },
  { key: "/documents/records", icon: <FolderOpenOutlined />, label: "Records" },
];

const operationsItems = [
  { key: "/operations/trips", icon: <CarOutlined />, label: "Trip Log" },
  {
    key: "/operations/maintenance",
    icon: <ToolOutlined />,
    label: "Maintenance",
  },
  {
    key: "/operations/attendance",
    icon: <ScheduleOutlined />,
    label: "Driver Attendance",
  },
  { key: "/operations/overrides", icon: <AuditOutlined />, label: "Overrides", badge: true },
];

// configure: true → HOD / Operations only (not Management or Outsourced Maintenance)
const planItems = [
  { key: "/maintenance-plan", icon: <DashboardOutlined />, label: "Plan" },
  { key: "/maintenance-plan/settings", icon: <SettingOutlined />, label: "Service Rules & Settings", configure: true },
];

// Active nav tab button style
const navTabStyle = (active, primaryColor, textSecondary) => ({
  color: active ? primaryColor : textSecondary,
  fontWeight: active ? 700 : 400,
  borderBottom: active ? `2px solid ${primaryColor}` : "2px solid transparent",
  borderRadius: 0,
  padding: "0 14px",
  height: 56,
  fontSize: 12,
  letterSpacing: "0.06em",
});

const AppLayout = () => {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, logout } = useAuth();
  const { canEdit, canAccessOperations, canAccessPreventive, isHod, isWorkshop, workshop } = useAccess();

  // HOD: trip overrides waiting for a decision (refreshed on navigation)
  const [pendingOverrides, setPendingOverrides] = useState(0);
  useEffect(() => {
    if (!isHod || !canAccessOperations) return;
    api.get("/documents/overrides/", { params: { status: "pending" } })
      .then((res) => setPendingOverrides(res.data.count ?? (res.data.results || res.data).length))
      .catch(() => {});
  }, [isHod, canAccessOperations, location.pathname]);
  const [pwModalOpen, setPwModalOpen] = useState(false);
  const [pwLoading, setPwLoading] = useState(false);
  const [pwForm] = Form.useForm();

  const isMasters = location.pathname.startsWith("/masters");
  const isOperations = location.pathname.startsWith("/operations");
  const isReports = location.pathname.startsWith("/reports");
  const isAdmin = location.pathname.startsWith("/admin");
  const isDocuments = location.pathname.startsWith("/documents");
  const isPlan = location.pathname.startsWith("/maintenance-plan");

  const handleChangePassword = async (values) => {
    setPwLoading(true);
    try {
      const res = await api.post('/auth/change-password/', {
        current_password: values.current_password,
        new_password: values.new_password,
      });
      localStorage.setItem('token', res.data.token);
      message.success('Password changed successfully.');
      setPwModalOpen(false);
      pwForm.resetFields();
    } catch (err) {
      message.error(err.response?.data?.error || 'Failed to change password.');
    } finally {
      setPwLoading(false);
    }
  };

  const userMenuItems = [
    {
      key: "change-password",
      icon: <LockOutlined />,
      label: "Change Password",
      onClick: () => setPwModalOpen(true),
    },
    { type: 'divider' },
    {
      key: "logout",
      icon: <LogoutOutlined />,
      label: "Sign Out",
      danger: true,
      onClick: async () => {
        await logout();
        navigate("/login");
      },
    },
  ];

  return (
    <Layout style={{ minHeight: "100vh", background: colors.bgBase }}>
      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <Header
        style={{
          background: colors.bgContainer,
          borderBottom: `1px solid ${colors.border}`,
          padding: "0 24px",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          height: 56,
          position: "sticky",
          top: 0,
          zIndex: 100,
        }}
      >
        {/* Left — Brand + Nav (shrinks so the sub-nav scrolls instead of pushing the user menu off-screen) */}
        <div style={{ display: "flex", alignItems: "center", gap: 24, minWidth: 0, flex: 1 }}>
          {/* Brand: logo + App name */}
          <Space
            size={0}
            align="center"
            style={{ cursor: "pointer", gap: 0, flexShrink: 0 }}
            onClick={() => navigate("/")}
          >
            {/* App name */}
            <div
              style={{
                background: colors.primary,
                borderRadius: "6px",
                padding: "0 12px",
                height: 36,
                display: "flex",
                alignItems: "center",
              }}
            >
              <Text
                style={{
                  color: colors.bgBase,
                  fontWeight: 800,
                  fontSize: 12,
                  letterSpacing: "0.06em",
                  textTransform: "uppercase",
                  whiteSpace: "nowrap",
                }}
              >
                Daily Tasking Tool Kit
              </Text>
            </div>
          </Space>

          {/* Divider */}
          <div style={{ width: 1, height: 24, background: colors.border, flexShrink: 0 }} />

          {/* Top nav tabs */}
          <Space size={0} style={{ flexShrink: 0 }}>
            {!isWorkshop && (<>
            <Button
              type="text"
              onClick={() => navigate("/masters/vehicles")}
              style={navTabStyle(
                isMasters,
                colors.primary,
                colors.textSecondary,
              )}
            >
              MASTERS
            </Button>
            <Button
              type="text"
              icon={<FileProtectOutlined />}
              onClick={() => navigate("/documents/compliance")}
              style={navTabStyle(
                isDocuments,
                colors.primary,
                colors.textSecondary,
              )}
            >
              DOCUMENTS
            </Button>
            </>)}
            {canAccessOperations && (
              <>
                <Button
                  type="text"
                  onClick={() => navigate("/operations/trips")}
                  style={navTabStyle(
                    isOperations,
                    colors.primary,
                    colors.textSecondary,
                  )}
                >
                  <Badge dot={pendingOverrides > 0} offset={[6, -2]}>
                    <span style={{ color: "inherit" }}>OPERATIONS</span>
                  </Badge>
                </Button>
                <Button
                  type="text"
                  icon={<BarChartOutlined />}
                  onClick={() => navigate("/reports")}
                  style={navTabStyle(
                    isReports,
                    colors.primary,
                    colors.textSecondary,
                  )}
                >
                  REPORTS
                </Button>
              </>
            )}
            {canAccessPreventive && (
              <Button
                type="text"
                icon={<ToolOutlined />}
                onClick={() => navigate("/maintenance-plan")}
                style={navTabStyle(
                  isPlan,
                  colors.primary,
                  colors.textSecondary,
                )}
              >
                MAINTENANCE PLAN
              </Button>
            )}
            {user?.is_superuser && (
              <Button
                type="text"
                icon={<SettingOutlined />}
                onClick={() => navigate("/admin")}
                style={navTabStyle(
                  isAdmin,
                  colors.primary,
                  colors.textSecondary,
                )}
              >
                ADMIN
              </Button>
            )}
          </Space>

          {/* Sub-nav — Masters */}
          {isMasters && (
            <>
              <div
                style={{ width: 1, height: 20, background: colors.border, flexShrink: 0 }}
              />
              <div style={{ display: "flex", gap: 2, overflowX: "auto", minWidth: 0, scrollbarWidth: "thin" }}>
                {mastersItems.filter((item) => canAccessOperations || !item.ops).map((item) => (
                  <Button
                    key={item.key}
                    type="text"
                    icon={item.icon}
                    onClick={() => navigate(item.key)}
                    style={{
                      color:
                        location.pathname === item.key
                          ? colors.primary
                          : colors.textSecondary,
                      fontSize: 12,
                      height: 32,
                    }}
                  >
                    {item.label}
                  </Button>
                ))}
              </div>
            </>
          )}

          {/* Sub-nav — Documents */}
          {isDocuments && (
            <>
              <div
                style={{ width: 1, height: 20, background: colors.border, flexShrink: 0 }}
              />
              <div style={{ display: "flex", gap: 2, overflowX: "auto", minWidth: 0 }}>
                {documentsItems.map((item) => (
                  <Button
                    key={item.key}
                    type="text"
                    icon={item.icon}
                    onClick={() => navigate(item.key)}
                    style={{
                      color: location.pathname.startsWith(item.key) ? colors.primary : colors.textSecondary,
                      fontSize: 12,
                      height: 32,
                    }}
                  >
                    {item.label}
                  </Button>
                ))}
              </div>
            </>
          )}

          {/* Sub-nav — Maintenance plan */}
          {isPlan && (
            <>
              <div
                style={{ width: 1, height: 20, background: colors.border, flexShrink: 0 }}
              />
              <div style={{ display: "flex", gap: 2, overflowX: "auto", minWidth: 0 }}>
                {planItems.filter((item) => !item.configure || (canEdit && !isWorkshop)).map((item) => (
                  <Button
                    key={item.key}
                    type="text"
                    icon={item.icon}
                    onClick={() => navigate(item.key)}
                    style={{
                      color: location.pathname === item.key ? colors.primary : colors.textSecondary,
                      fontSize: 12,
                      height: 32,
                    }}
                  >
                    {item.label}
                  </Button>
                ))}
              </div>
            </>
          )}

          {/* Sub-nav — Operations */}
          {isOperations && (
            <>
              <div
                style={{ width: 1, height: 20, background: colors.border, flexShrink: 0 }}
              />
              <div style={{ display: "flex", gap: 2, overflowX: "auto", minWidth: 0, scrollbarWidth: "thin" }}>
                {operationsItems.map((item) => (
                  <Button
                    key={item.key}
                    type="text"
                    icon={item.icon}
                    onClick={() => navigate(item.key)}
                    style={{
                      color:
                        location.pathname === item.key
                          ? colors.primary
                          : colors.textSecondary,
                      fontSize: 12,
                      height: 32,
                    }}
                  >
                    {item.badge && pendingOverrides > 0
                      ? <Badge count={pendingOverrides} size="small" offset={[8, -2]}><span style={{ color: "inherit" }}>{item.label}</span></Badge>
                      : item.label}
                  </Button>
                ))}
              </div>
            </>
          )}
        </div>

        {/* Right — User menu */}
        <Dropdown menu={{ items: userMenuItems }} placement="bottomRight">
          <Space style={{ cursor: "pointer", flexShrink: 0, marginLeft: 16 }}>
            <div
              style={{
                width: 30,
                height: 30,
                background: colors.bgElevated,
                borderRadius: "50%",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
              }}
            >
              <UserOutlined
                style={{ color: colors.textSecondary, fontSize: 14 }}
              />
            </div>
            <Text style={{ color: colors.textSecondary, fontSize: 13 }}>
              {user?.full_name || user?.username}
            </Text>
            {!canEdit && <Tag style={{ marginInlineEnd: 0 }}>Read-only</Tag>}
            {isWorkshop && workshop && <Tag color="purple" style={{ marginInlineEnd: 0 }}>{workshop.name}</Tag>}
            <DownOutlined
              style={{ color: colors.textSecondary, fontSize: 10 }}
            />
          </Space>
        </Dropdown>
      </Header>

      {/* ── Main content ───────────────────────────────────────────────────── */}
      <Content style={{ padding: "24px", background: colors.bgBase }}>
        <Outlet />
      </Content>

      {/* ── Change Password Modal ──────────────────────────────────────────── */}
      <Modal
        title={<Space><LockOutlined style={{ color: colors.primary }} /><span style={{ color: colors.textPrimary }}>Change Password</span></Space>}
        open={pwModalOpen}
        onCancel={() => { setPwModalOpen(false); pwForm.resetFields(); }}
        onOk={() => pwForm.submit()}
        okText="Change Password"
        confirmLoading={pwLoading}
        okButtonProps={{ style: { background: colors.primary, borderColor: colors.primary, color: colors.bgBase } }}
      >
        <Form form={pwForm} layout="vertical" onFinish={handleChangePassword} style={{ marginTop: 16 }}>
          <Form.Item name="current_password" label={<span style={{ color: colors.textSecondary }}>Current Password</span>} rules={[{ required: true, message: 'Required' }]}>
            <Input.Password />
          </Form.Item>
          <Form.Item name="new_password" label={<span style={{ color: colors.textSecondary }}>New Password</span>} rules={[{ required: true, message: 'Required' }, { min: 8, message: 'Minimum 8 characters' }]}>
            <Input.Password />
          </Form.Item>
          <Form.Item name="confirm_password" label={<span style={{ color: colors.textSecondary }}>Confirm New Password</span>}
            rules={[{ required: true, message: 'Required' }, ({ getFieldValue }) => ({
              validator(_, value) {
                if (!value || getFieldValue('new_password') === value) return Promise.resolve();
                return Promise.reject('Passwords do not match.');
              },
            })]}>
            <Input.Password />
          </Form.Item>
        </Form>
      </Modal>

      {/* ── Footer ─────────────────────────────────────────────────────────── */}
      <Footer
        style={{
          background: colors.bgContainer,
          borderTop: `1px solid ${colors.border}`,
          padding: "10px 24px",
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <Tooltip
          title="Developed by Hassan Zia"
          placement="top"
          mouseEnterDelay={0.1}
        >
          <Text
            style={{
              color: colors.textSecondary,
              fontSize: 11,
              letterSpacing: "0.05em",
              cursor: "default",
              userSelect: "none",
            }}
          >
            Daily Tasking Tool - V1.0-2026
          </Text>
        </Tooltip>
      </Footer>
    </Layout>
  );
};

export default AppLayout;
