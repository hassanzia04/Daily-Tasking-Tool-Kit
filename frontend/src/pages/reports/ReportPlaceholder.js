import React from 'react';
import { Button, Typography } from 'antd';
import { ArrowLeftOutlined, BarChartOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { colors } from '../../theme';

const { Text, Title } = Typography;

const ReportPlaceholder = ({ title }) => {
  const navigate = useNavigate();
  return (
    <div>
      <Button
        type="text"
        icon={<ArrowLeftOutlined />}
        onClick={() => navigate('/reports')}
        style={{ color: colors.textSecondary, marginBottom: 24, padding: 0 }}
      >
        Back to Reports
      </Button>

      <div style={{ textAlign: 'center', paddingTop: 60 }}>
        <BarChartOutlined style={{ fontSize: 48, color: colors.border, marginBottom: 16 }} />
        <Title level={4} style={{ color: colors.textPrimary, marginBottom: 8 }}>{title}</Title>
        <Text style={{ color: colors.textSecondary, fontSize: 13 }}>
          This report is being built.
        </Text>
      </div>
    </div>
  );
};

export default ReportPlaceholder;
