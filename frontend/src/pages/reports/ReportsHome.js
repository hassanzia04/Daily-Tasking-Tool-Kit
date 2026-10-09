import React from "react";
import { Row, Col, Card, Typography, Space } from "antd";
import {
  FileTextOutlined,
  ToolOutlined,
  TeamOutlined,
  BarChartOutlined,
  AimOutlined,
} from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { useAccess } from "../../context/AuthContext";
import { colors } from "../../theme";

const { Text, Title } = Typography;

const ReportLink = ({ icon, label, path }) => {
  const navigate = useNavigate();
  return (
    <div
      onClick={() => navigate(path)}
      style={{
        display: "flex",
        alignItems: "center",
        gap: 10,
        padding: "10px 16px",
        borderRadius: 6,
        cursor: "pointer",
        transition: "background 0.15s",
        color: colors.primary,
        fontWeight: 500,
        fontSize: 13,
        border: `1px solid transparent`,
      }}
      onMouseEnter={(e) => {
        e.currentTarget.style.background = colors.bgElevated;
        e.currentTarget.style.borderColor = colors.border;
      }}
      onMouseLeave={(e) => {
        e.currentTarget.style.background = "transparent";
        e.currentTarget.style.borderColor = "transparent";
      }}
    >
      {React.cloneElement(icon, {
        style: { fontSize: 15, color: colors.primary },
      })}
      <Text style={{ color: colors.primary, fontWeight: 500, fontSize: 13 }}>
        {label}
      </Text>
    </div>
  );
};

const ReportsHome = () => {
  const { canViewKpis } = useAccess();
  return (
  <div style={{ maxWidth: 800, margin: "60px auto 0" }}>
    <Title
      level={5}
      style={{
        color: colors.textSecondary,
        textAlign: "center",
        marginBottom: 32,
        letterSpacing: "0.08em",
      }}
    >
      SELECT A REPORT
    </Title>

    <Row gutter={24}>
      {/* Daily Reports */}
      <Col xs={24} md={12}>
        <Card
          style={{
            background: colors.bgContainer,
            border: `1px solid ${colors.border}`,
            borderRadius: 10,
            height: "100%",
          }}
          styles={{ body: { padding: 0 } }}
        >
          {/* Header */}
          <div
            style={{
              padding: "20px 24px 16px",
              borderBottom: `1px solid ${colors.border}`,
              textAlign: "center",
            }}
          >
            <Title
              level={5}
              style={{
                color: colors.textPrimary,
                margin: 0,
                fontWeight: 700,
                letterSpacing: "0.04em",
              }}
            >
              Daily Reports
            </Title>
          </div>

          {/* Links */}
          <Space
            direction="vertical"
            style={{ width: "100%", padding: "12px 8px 16px" }}
            size={2}
          >
            <ReportLink
              icon={<FileTextOutlined />}
              label="Operations Report"
              path="/reports/daily/operations"
            />
            <ReportLink
              icon={<ToolOutlined />}
              label="Maintenance Report"
              path="/reports/daily/maintenance"
            />
            <ReportLink
              icon={<TeamOutlined />}
              label="Drivers Attendance Report"
              path="/reports/daily/attendance"
            />
          </Space>
        </Card>
      </Col>

      {/* Monthly Reports */}
      <Col xs={24} md={12}>
        <Card
          style={{
            background: colors.bgContainer,
            border: `1px solid ${colors.border}`,
            borderRadius: 10,
            height: "100%",
          }}
          styles={{ body: { padding: 0 } }}
        >
          {/* Header */}
          <div
            style={{
              padding: "20px 24px 16px",
              borderBottom: `1px solid ${colors.border}`,
              textAlign: "center",
            }}
          >
            <Title
              level={5}
              style={{
                color: colors.textPrimary,
                margin: 0,
                fontWeight: 700,
                letterSpacing: "0.04em",
              }}
            >
              Monthly Reports
            </Title>
          </div>

          {/* Links */}
          <Space
            direction="vertical"
            style={{ width: "100%", padding: "12px 8px 16px" }}
            size={2}
          >
            <ReportLink
              icon={<FileTextOutlined />}
              label="Operations Report"
              path="/reports/monthly/operations"
            />
            <ReportLink
              icon={<ToolOutlined />}
              label="Maintenance Report"
              path="/reports/monthly/maintenance"
            />
            <ReportLink
              icon={<BarChartOutlined />}
              label="Utilization Reports"
              path="/reports/monthly/utilization"
            />
            <ReportLink
              icon={<TeamOutlined />}
              label="Drivers Attendance Report"
              path="/reports/monthly/attendance"
            />
            {canViewKpis && (
              <ReportLink
                icon={<AimOutlined />}
                label="KPIs"
                path="/reports/monthly/kpis"
              />
            )}
          </Space>
        </Card>
      </Col>
    </Row>
  </div>
  );
};

export default ReportsHome;
