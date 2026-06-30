import React, { useState, useEffect, useCallback } from "react";
import {
  Row,
  Col,
  Card,
  DatePicker,
  Typography,
  Space,
  Button,
  Spin,
  Segmented,
  Select,
} from "antd";
import {
  ArrowLeftOutlined,
  ReloadOutlined,
  DollarOutlined,
  DownloadOutlined,
  CarOutlined,
  TeamOutlined,
  InfoCircleOutlined,
  CheckCircleFilled,
  ExclamationCircleFilled,
  CloseCircleFilled,
} from "@ant-design/icons";
import dayjs from "dayjs";
import * as XLSX from "xlsx";
import { useNavigate } from "react-router-dom";
import { getMonthlyReport, getAISummary } from "../../api/operations";
import { colors } from "../../theme";

const { Text, Title } = Typography;

const fmt = (n, dec = 0) =>
  n == null
    ? "—"
    : Number(n).toLocaleString("en-US", {
        minimumFractionDigits: dec,
        maximumFractionDigits: dec,
      });

// ── Health traffic light ───────────────────────────────────────────────────
const HEALTH_COLOR = {
  good: colors.success,
  warn: colors.amber,
  bad: colors.error,
};
const HEALTH_LABEL = { good: "Healthy", warn: "Caution", bad: "Alert" };
const HEALTH_ICON = {
  good: <CheckCircleFilled style={{ color: colors.success, fontSize: 14 }} />,
  warn: (
    <ExclamationCircleFilled style={{ color: colors.amber, fontSize: 14 }} />
  ),
  bad: <CloseCircleFilled style={{ color: colors.error, fontSize: 14 }} />,
};

const HealthRow = ({ label, status, detail, last }) => (
  <div
    style={{
      display: "flex",
      alignItems: "center",
      justifyContent: "space-between",
      padding: "10px 0",
      borderBottom: last ? "none" : `1px solid ${colors.border}`,
    }}
  >
    <Space size={6}>
      {HEALTH_ICON[status]}
      <Text
        style={{ color: colors.textPrimary, fontSize: 13, fontWeight: 600 }}
      >
        {label}
      </Text>
    </Space>
    <Space direction="vertical" align="end" size={0}>
      <Text
        style={{
          color: HEALTH_COLOR[status],
          fontSize: 11,
          fontWeight: 700,
          textTransform: "uppercase",
          letterSpacing: "0.06em",
        }}
      >
        {HEALTH_LABEL[status]}
      </Text>
      <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
        {detail}
      </Text>
    </Space>
  </div>
);

// ── Multi-segment donut (CSS conic-gradient) ───────────────────────────────
const DonutChart = ({ segments, size = 108 }) => {
  const total = segments.reduce((s, g) => s + (g.value || 0), 0) || 1;
  const onTripPct = Math.round(((segments[0]?.value || 0) / total) * 100);
  let cum = 0;
  const stops = segments
    .map((g) => {
      const start = (cum / total) * 360;
      cum += g.value || 0;
      const end = (cum / total) * 360;
      return `${g.color} ${start}deg ${end}deg`;
    })
    .join(", ");

  return (
    <div
      style={{
        position: "relative",
        width: size,
        height: size,
        margin: "0 auto",
      }}
    >
      <div
        style={{
          width: size,
          height: size,
          borderRadius: "50%",
          background: `conic-gradient(${stops})`,
        }}
      />
      <div
        style={{
          position: "absolute",
          top: "50%",
          left: "50%",
          transform: "translate(-50%, -50%)",
          width: size * 0.6,
          height: size * 0.6,
          borderRadius: "50%",
          background: colors.bgContainer,
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
        }}
      >
        <Text
          style={{
            color: colors.textPrimary,
            fontSize: size * 0.17,
            fontWeight: 800,
            lineHeight: 1,
          }}
        >
          {onTripPct}%
        </Text>
        <Text
          style={{
            color: colors.textSecondary,
            fontSize: size * 0.09,
            lineHeight: 1.2,
          }}
        >
          on trip
        </Text>
      </div>
    </div>
  );
};

const RingLegend = ({ items, total, totalLabel = "Total fleet" }) => (
  <div style={{ marginTop: 12 }}>
    {items.map(({ color, label, value }) => (
      <div
        key={label}
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: 6,
        }}
      >
        <Space size={6}>
          <div
            style={{
              width: 10,
              height: 10,
              borderRadius: "50%",
              background: color,
              flexShrink: 0,
            }}
          />
          <Text style={{ color: colors.textSecondary, fontSize: 12 }}>
            {label}
          </Text>
        </Space>
        <Text
          style={{
            color: colors.textPrimary,
            fontSize: 12,
            fontWeight: 700,
            fontFamily: "monospace",
          }}
        >
          {fmt(value, 1)}{" "}
          <Text style={{ color: colors.textSecondary, fontSize: 10 }}>
            avg/day
          </Text>
        </Text>
      </div>
    ))}
    <div
      style={{
        borderTop: `1px solid ${colors.border}`,
        marginTop: 6,
        paddingTop: 6,
        display: "flex",
        justifyContent: "space-between",
      }}
    >
      <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
        {totalLabel}
      </Text>
      <Text
        style={{ color: colors.textPrimary, fontSize: 12, fontWeight: 700 }}
      >
        {total}
      </Text>
    </div>
  </div>
);

// ── Month-over-month delta badge ───────────────────────────────────────────
const DeltaBadge = ({
  current,
  prev,
  prevLabel,
  prefix = "",
  suffix = "",
  decimals = 0,
}) => {
  if (prev == null || prev === 0) return null;
  const delta = current - prev;
  const pct = Math.round((delta / prev) * 100);
  const up = delta >= 0;
  const color = up ? colors.success : colors.error;
  const arrow = up ? "↑" : "↓";
  return (
    <div
      style={{
        marginTop: 8,
        paddingTop: 8,
        borderTop: `1px solid ${colors.border}`,
        display: "flex",
        alignItems: "center",
        justifyContent: "center",
        gap: 6,
      }}
    >
      <Text style={{ color, fontSize: 12, fontWeight: 700 }}>
        {arrow} {up ? "+" : ""}
        {fmt(delta, decimals)}
        {suffix} ({up ? "+" : ""}
        {pct}%)
      </Text>
      <Text style={{ color: colors.textSecondary, fontSize: 11 }}>
        vs {prevLabel}
      </Text>
    </div>
  );
};

// ── Hero KPI card ──────────────────────────────────────────────────────────
const HeroCard = ({
  label,
  value,
  valueColor,
  sub,
  subColor,
  subLabel,
  delta,
}) => (
  <Card
    style={{
      background: colors.bgContainer,
      border: `1px solid ${colors.border}`,
      borderRadius: 8,
      height: "100%",
    }}
    styles={{ body: { padding: "16px 14px", textAlign: "center" } }}
  >
    <Text
      style={{
        color: colors.textSecondary,
        fontSize: 11,
        textTransform: "uppercase",
        letterSpacing: "0.07em",
        display: "block",
        marginBottom: 6,
      }}
    >
      {label}
    </Text>
    <Text
      style={{
        color: valueColor || colors.primary,
        fontSize: 26,
        fontWeight: 800,
        display: "block",
        lineHeight: 1.1,
      }}
    >
      {value}
    </Text>
    {sub !== undefined && (
      <Text
        style={{
          color: subColor || colors.textSecondary,
          fontSize: 13,
          fontWeight: 600,
          display: "block",
          marginTop: 2,
        }}
      >
        {sub}
      </Text>
    )}
    {subLabel && (
      <Text
        style={{ color: colors.textSecondary, fontSize: 10, display: "block" }}
      >
        {subLabel}
      </Text>
    )}
    {delta}
  </Card>
);

// ── Horizontal bar chart ───────────────────────────────────────────────────
const BarChart = ({ data, metric, color, nameKey = "customer" }) => {
  const max = Math.max(...data.map((d) => d[metric] || 0), 1);
  return (
    <div style={{ padding: "8px 0" }}>
      {data.map((row, i) => {
        const val = row[metric] || 0;
        const pct = (val / max) * 100;
        const label =
          metric === "revenue"
            ? `OMR ${fmt(val, 0)}`
            : metric === "kms"
              ? `${fmt(val, 0)} km`
              : `${fmt(val, 0)} trips`;
        return (
          <div key={i} style={{ marginBottom: 10 }}>
            <Row justify="space-between" style={{ marginBottom: 3 }}>
              <Text
                style={{
                  color: colors.textPrimary,
                  fontSize: 12,
                  fontWeight: 600,
                }}
              >
                {row[nameKey]}
              </Text>
              <Text
                style={{
                  color,
                  fontSize: 12,
                  fontWeight: 700,
                  fontFamily: "monospace",
                }}
              >
                {label}
              </Text>
            </Row>
            <div
              style={{
                background: colors.bgElevated,
                borderRadius: 4,
                height: 10,
                overflow: "hidden",
              }}
            >
              <div
                style={{
                  height: "100%",
                  width: `${pct}%`,
                  background: color,
                  borderRadius: 4,
                  transition: "width 0.5s ease",
                }}
              />
            </div>
          </div>
        );
      })}
    </div>
  );
};

// ── Main component ─────────────────────────────────────────────────────────
const MonthlyOperationsReport = () => {
  const navigate = useNavigate();
  const [selectedMonth, setSelectedMonth] = useState(dayjs());
  const [chartMetric, setChartMetric] = useState("revenue");
  const [chartCustomers, setChartCustomers] = useState([]);
  const [subconChartMetric, setSubconChartMetric] = useState("revenue");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [summary, setSummary] = useState(null);
  const [summaryLoading, setSummaryLoading] = useState(false);

  const load = useCallback(async (m) => {
    setLoading(true);
    setError(null);
    setSummary(null);
    try {
      const res = await getMonthlyReport(m.format("YYYY-MM"));
      setData(res.data);
      setChartCustomers([]);
    } catch {
      setError("Failed to load report data.");
    } finally {
      setLoading(false);
    }
  }, []);

  const generateSummary = async () => {
    if (!data) return;
    setSummaryLoading(true);
    setSummary(null);
    try {
      const res = await getAISummary("monthly", data);
      setSummary(res.data.summary);
    } catch (err) {
      const msg =
        err?.response?.data?.error || err?.message || "Request failed.";
      setSummary(`Error: ${msg}`);
    } finally {
      setSummaryLoading(false);
    }
  };

  useEffect(() => {
    load(selectedMonth);
  }, [selectedMonth, load]);

  const D = data;
  const S = D?.summary;

  // ── Derived metrics ──────────────────────────────────────────────────────
  const totalRevenue = S ? (S.amls_revenue || 0) + (S.subcon_revenue || 0) : 0;
  const totalTrips = S ? (S.amls_trips || 0) + (S.subcon_trips || 0) : 0;

  const P = D?.prev_month;
  const prevLabel = P?.label || "";
  const prevTotalTrips = P ? (P.amls_trips || 0) + (P.subcon_trips || 0) : null;
  const prevRevenue = P
    ? (P.amls_revenue || 0) + (P.subcon_revenue || 0)
    : null;

  // Fleet averages
  const totalTrucks = S?.total_trucks || 0;
  const avgOnTripTrucks = S?.avg_on_trip_trucks || 0;
  const avgIdleTrucks = S?.avg_idle_trucks || 0;
  const avgVorTrucks = S?.avg_vor_trucks || 0;
  const fleetIdlePct =
    totalTrucks > 0 ? (avgIdleTrucks / totalTrucks) * 100 : 0;
  const fleetHealth =
    fleetIdlePct < 20 ? "good" : fleetIdlePct < 40 ? "warn" : "bad";

  // Driver averages
  const totalDrivers = S?.total_drivers || 0;
  const avgOnTripDrivers = S?.avg_on_trip_drivers || 0;
  const avgIdleDrivers = S?.avg_idle_drivers || 0;
  const avgUnavailDrivers = S?.avg_unavailable_drivers || 0;
  const driverUnavailPct =
    totalDrivers > 0 ? (avgUnavailDrivers / totalDrivers) * 100 : 0;
  const driverHealth =
    driverUnavailPct < 10 ? "good" : driverUnavailPct < 25 ? "warn" : "bad";

  // Fleet donut segments: on trip, idle, VOR
  const fleetSegments = [
    { label: "Avg On Trip", value: avgOnTripTrucks, color: "#4CAF82" },
    { label: "Avg Idle", value: avgIdleTrucks, color: colors.amber },
    { label: "Avg VOR", value: avgVorTrucks, color: colors.error },
  ];

  // Driver donut segments: on trip, idle, unavailable
  const driverSegments = [
    { label: "Avg On Trip", value: avgOnTripDrivers, color: "#4CAF82" },
    { label: "Avg Idle", value: avgIdleDrivers, color: colors.amber },
    { label: "Avg Unavailable", value: avgUnavailDrivers, color: colors.error },
  ];

  // Filtered + sorted chart data
  const chartData = (() => {
    if (!D) return [];
    let rows = D.customer_breakdown;
    if (chartCustomers.length > 0)
      rows = rows.filter((r) => chartCustomers.includes(r.customer));
    return [...rows].sort(
      (a, b) => (b[chartMetric] || 0) - (a[chartMetric] || 0),
    );
  })();

  const metricColor = {
    revenue: colors.success,
    trips: colors.info,
    kms: colors.amber,
  };

  const sectionLabel = (icon, text) => (
    <Space>
      {React.cloneElement(icon, { style: { color: colors.primary } })}
      <Text
        style={{
          color: colors.textPrimary,
          fontWeight: 700,
          fontSize: 12,
          textTransform: "uppercase",
          letterSpacing: "0.06em",
        }}
      >
        {text}
      </Text>
    </Space>
  );

  return (
    <div style={{ maxWidth: 1300, margin: "0 auto" }}>
      {/* ── Header ─────────────────────────────────────────────────────── */}
      <Row justify="space-between" align="middle" style={{ marginBottom: 20 }}>
        <Space>
          <Button
            type="text"
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate("/reports")}
            style={{ color: colors.textSecondary, padding: 0 }}
          />
          <Title level={5} style={{ color: colors.textPrimary, margin: 0 }}>
            Monthly Operations Report
          </Title>
        </Space>
        <Space wrap>
          <Button
            onClick={() => setSelectedMonth((m) => m.subtract(1, "month"))}
            style={{ borderColor: colors.border, color: colors.textSecondary }}
          >
            ← Prev
          </Button>
          <DatePicker
            picker="month"
            value={selectedMonth}
            onChange={(m) => m && setSelectedMonth(m)}
            format="MMM YYYY"
            allowClear={false}
            disabledDate={(d) => d && d.isAfter(dayjs(), "month")}
            style={{ borderColor: colors.border }}
          />
          <Button
            onClick={() =>
              setSelectedMonth((m) => {
                const n = m.add(1, "month");
                return n.isAfter(dayjs(), "month") ? m : n;
              })
            }
            style={{ borderColor: colors.border, color: colors.textSecondary }}
          >
            Next →
          </Button>
          <Button
            icon={<ReloadOutlined />}
            onClick={() => load(selectedMonth)}
            loading={loading}
          />
          {D && (
            <Button
              icon={<DownloadOutlined />}
              onClick={() => {
                const wb = XLSX.utils.book_new();
                const s = D.summary;
                const summaryRows = [
                  ["Metric", "Value"],
                  ["Month", D.month],
                  ["AMLS Trips", s.amls_trips],
                  ["Subcon Trips", s.subcon_trips],
                  ["AMLS Revenue (OMR)", s.amls_revenue],
                  ["Subcon Revenue (OMR)", s.subcon_revenue],
                  ["KMs Covered", s.total_kms],
                  ["Revenue per KM", s.revenue_per_km],
                  ["Total Trucks", s.total_trucks],
                  ["Avg On Trip Trucks/Day", s.avg_on_trip_trucks],
                  ["Avg Idle Trucks/Day", s.avg_idle_trucks],
                  ["Avg VOR Trucks/Day", s.avg_vor_trucks],
                  ["Total Drivers", s.total_drivers],
                  ["Avg On Trip Drivers/Day", s.avg_on_trip_drivers],
                  ["Avg Idle Drivers/Day", s.avg_idle_drivers],
                  ["Avg Unavailable Drivers/Day", s.avg_unavailable_drivers],
                ];
                XLSX.utils.book_append_sheet(
                  wb,
                  XLSX.utils.aoa_to_sheet(summaryRows),
                  "Summary",
                );
                const custRows = [
                  ["Customer", "Revenue (OMR)", "Trips", "KMs"],
                  ...(D.customer_breakdown || []).map((r) => [
                    r.customer,
                    r.revenue,
                    r.trips,
                    r.kms,
                  ]),
                ];
                XLSX.utils.book_append_sheet(
                  wb,
                  XLSX.utils.aoa_to_sheet(custRows),
                  "Customer Breakdown",
                );
                XLSX.writeFile(wb, `monthly_ops_${D.month}.xlsx`);
              }}
            >
              Export Excel
            </Button>
          )}
        </Space>
      </Row>

      <Spin spinning={loading}>
        {error && <Text style={{ color: colors.error }}>{error}</Text>}

        {D && S && (
          <Space direction="vertical" size={16} style={{ width: "100%" }}>
            {/* ── Hero KPIs ─────────────────────────────────────────────── */}
            <Row gutter={[12, 12]}>
              <Col xs={24} sm={12} lg={6}>
                <HeroCard
                  label="Total Trips"
                  value={fmt(totalTrips)}
                  valueColor={colors.info}
                  sub={`AMLS ${fmt(S.amls_trips)}  ·  Subcon ${fmt(S.subcon_trips)}`}
                  delta={
                    <DeltaBadge
                      current={totalTrips}
                      prev={prevTotalTrips}
                      prevLabel={prevLabel}
                    />
                  }
                />
              </Col>
              <Col xs={24} sm={12} lg={6}>
                <HeroCard
                  label="Revenue Achieved"
                  value={`OMR ${fmt(totalRevenue, 0)}`}
                  valueColor={colors.success}
                  sub={`AMLS ${fmt(S.amls_revenue, 0)}  ·  Subcon ${fmt(S.subcon_revenue, 0)}`}
                  subColor={colors.textSecondary}
                  delta={
                    <DeltaBadge
                      current={totalRevenue}
                      prev={prevRevenue}
                      prevLabel={prevLabel}
                      suffix=" OMR"
                    />
                  }
                />
              </Col>
              <Col xs={24} sm={12} lg={6}>
                <HeroCard
                  label="KMs Covered (AMLS)"
                  value={`${fmt(S.total_kms, 0)} km`}
                  valueColor={colors.textPrimary}
                  sub={`OMR ${fmt(S.revenue_per_km, 3)} / km`}
                  subColor={colors.amber}
                  subLabel="Revenue per KM"
                  delta={
                    <DeltaBadge
                      current={S.total_kms}
                      prev={P?.total_kms}
                      prevLabel={prevLabel}
                      suffix=" km"
                    />
                  }
                />
              </Col>
              <Col xs={24} sm={12} lg={6}>
                <HeroCard
                  label="Avg Trucks On Trip / Day"
                  value={fmt(S.avg_on_trip_trucks, 1)}
                  valueColor={colors.primary}
                  sub={`of ${totalTrucks} total trucks`}
                  subColor={colors.textSecondary}
                  subLabel={`Avg idle ${fmt(S.avg_idle_trucks, 1)}  ·  VOR ${fmt(S.avg_vor_trucks, 1)}`}
                  delta={
                    <DeltaBadge
                      current={S.avg_on_trip_trucks}
                      prev={P?.avg_on_trip_trucks}
                      prevLabel={prevLabel}
                      decimals={1}
                    />
                  }
                />
              </Col>
            </Row>

            {/* ── Operations Health + Fleet Ring + Driver Ring ───────────── */}
            <Row gutter={[12, 12]}>
              {/* Operations Health */}
              <Col xs={24} md={8}>
                <Card
                  style={{
                    background: colors.bgContainer,
                    border: `1px solid ${colors.border}`,
                    borderRadius: 8,
                    height: "100%",
                  }}
                  styles={{ body: { padding: "14px 16px" } }}
                >
                  <Text
                    style={{
                      color: colors.textSecondary,
                      fontSize: 11,
                      fontWeight: 700,
                      textTransform: "uppercase",
                      letterSpacing: "0.07em",
                      display: "block",
                      marginBottom: 4,
                    }}
                  >
                    Monthly Health
                  </Text>
                  <HealthRow
                    label="Fleet Utilisation"
                    status={fleetHealth}
                    detail={`Avg ${fmt(fleetIdlePct, 0)}% idle trucks`}
                  />
                  <HealthRow
                    label="Driver Availability"
                    status={driverHealth}
                    detail={`Avg ${fmt(driverUnavailPct, 0)}% unavailable`}
                    last
                  />
                </Card>
              </Col>

              {/* Fleet Utilisation Ring */}
              <Col xs={24} md={8}>
                <Card
                  style={{
                    background: colors.bgContainer,
                    border: `1px solid ${colors.border}`,
                    borderRadius: 8,
                    height: "100%",
                  }}
                  styles={{ body: { padding: "14px 16px" } }}
                >
                  <Text
                    style={{
                      color: colors.textSecondary,
                      fontSize: 11,
                      fontWeight: 700,
                      textTransform: "uppercase",
                      letterSpacing: "0.07em",
                      display: "block",
                      marginBottom: 12,
                    }}
                  >
                    Fleet Utilisation (avg/day)
                  </Text>
                  <DonutChart segments={fleetSegments} size={100} />
                  <RingLegend items={fleetSegments} total={totalTrucks} totalLabel="Total Fleet" />
                </Card>
              </Col>

              {/* Driver Utilisation Ring */}
              <Col xs={24} md={8}>
                <Card
                  style={{
                    background: colors.bgContainer,
                    border: `1px solid ${colors.border}`,
                    borderRadius: 8,
                    height: "100%",
                  }}
                  styles={{ body: { padding: "14px 16px" } }}
                >
                  <Text
                    style={{
                      color: colors.textSecondary,
                      fontSize: 11,
                      fontWeight: 700,
                      textTransform: "uppercase",
                      letterSpacing: "0.07em",
                      display: "block",
                      marginBottom: 12,
                    }}
                  >
                    Driver Availability (avg/day)
                  </Text>
                  <DonutChart segments={driverSegments} size={100} />
                  <RingLegend items={driverSegments} total={totalDrivers} totalLabel="Total Strength" />
                </Card>
              </Col>
            </Row>

            {/* ── AI Summary ────────────────────────────────────────────── */}
            <Card
              style={{
                background: colors.bgContainer,
                border: `1px solid ${colors.border}`,
                borderRadius: 8,
              }}
              styles={{ body: { padding: "12px 16px" } }}
            >
              <Row
                justify="space-between"
                align="middle"
                style={{ marginBottom: 10 }}
              >
                <Space>
                  <InfoCircleOutlined style={{ color: colors.primary }} />
                  <Text
                    style={{
                      color: colors.textPrimary,
                      fontWeight: 700,
                      fontSize: 12,
                      textTransform: "uppercase",
                      letterSpacing: "0.06em",
                    }}
                  >
                    AI Summary
                  </Text>
                </Space>
                <Button
                  type="primary"
                  size="small"
                  loading={summaryLoading}
                  disabled={!data}
                  onClick={generateSummary}
                  style={{
                    background: colors.primary,
                    borderColor: colors.primary,
                    color: colors.bgBase,
                    fontWeight: 600,
                  }}
                >
                  {summary ? "Regenerate" : "Generate AI Summary"}
                </Button>
              </Row>
              {summary ? (
                <div
                  style={{
                    background: colors.bgElevated,
                    borderRadius: 6,
                    padding: "14px 16px",
                    border: `1px solid ${colors.border}`,
                  }}
                >
                  <Text
                    style={{
                      color: colors.textPrimary,
                      fontSize: 13,
                      lineHeight: 1.8,
                    }}
                  >
                    {summary}
                  </Text>
                </div>
              ) : (
                <div
                  style={{
                    minHeight: 56,
                    border: `1px dashed ${colors.border}`,
                    borderRadius: 6,
                    padding: "12px 16px",
                    display: "flex",
                    alignItems: "center",
                  }}
                >
                  <Text style={{ color: colors.textSecondary, fontSize: 13 }}>
                    Click "Generate AI Summary" for an executive-level analysis
                    of this month's performance.
                  </Text>
                </div>
              )}
            </Card>

            {/* ── Customer Performance ──────────────────────────────────── */}
            <Card
              style={{
                background: colors.bgContainer,
                border: `1px solid ${colors.border}`,
                borderRadius: 8,
              }}
              styles={{ body: { padding: 0 } }}
            >
              <div
                style={{
                  padding: "12px 16px",
                  borderBottom: `1px solid ${colors.border}`,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                  flexWrap: "wrap",
                  gap: 8,
                }}
              >
                {sectionLabel(<DollarOutlined />, "Customer Performance")}
                <Space wrap>
                  <Select
                    mode="multiple"
                    placeholder="All customers"
                    size="small"
                    style={{ minWidth: 200, maxWidth: 360 }}
                    value={chartCustomers}
                    onChange={setChartCustomers}
                    allowClear
                    options={(D.customer_breakdown || []).map((r) => ({
                      label: r.customer,
                      value: r.customer,
                    }))}
                  />
                  <Segmented
                    size="small"
                    value={chartMetric}
                    onChange={setChartMetric}
                    options={[
                      { label: "Revenue", value: "revenue" },
                      { label: "Trips", value: "trips" },
                      { label: "KMs", value: "kms" },
                    ]}
                  />
                </Space>
              </div>
              <div style={{ padding: "16px 20px" }}>
                {chartData.length > 0 ? (
                  <BarChart
                    data={chartData}
                    metric={chartMetric}
                    color={metricColor[chartMetric]}
                  />
                ) : (
                  <Text style={{ color: colors.textSecondary }}>
                    No customer data for this period.
                  </Text>
                )}
              </div>
            </Card>

            {/* ── Subcontractor Performance ─────────────────────────────── */}
            {(D.subcon_breakdown || []).length > 0 && (
              <Card
                style={{
                  background: colors.bgContainer,
                  border: `1px solid ${colors.border}`,
                  borderRadius: 8,
                }}
                styles={{ body: { padding: 0 } }}
              >
                <div
                  style={{
                    padding: "12px 16px",
                    borderBottom: `1px solid ${colors.border}`,
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    flexWrap: "wrap",
                    gap: 8,
                  }}
                >
                  {sectionLabel(<TeamOutlined />, "Subcontractor Performance")}
                  <Segmented
                    size="small"
                    value={subconChartMetric}
                    onChange={setSubconChartMetric}
                    options={[
                      { label: "Revenue", value: "revenue" },
                      { label: "Trips", value: "trips" },
                    ]}
                  />
                </div>
                <div style={{ padding: "16px 20px" }}>
                  <BarChart
                    data={[...(D.subcon_breakdown || [])].sort(
                      (a, b) =>
                        (b[subconChartMetric] || 0) -
                        (a[subconChartMetric] || 0),
                    )}
                    metric={subconChartMetric}
                    color={metricColor[subconChartMetric]}
                    nameKey="name"
                  />
                </div>
              </Card>
            )}
          </Space>
        )}

        {!loading && !D && !error && (
          <Text style={{ color: colors.textSecondary }}>
            Select a month to load the report.
          </Text>
        )}
      </Spin>
    </div>
  );
};

export default MonthlyOperationsReport;
