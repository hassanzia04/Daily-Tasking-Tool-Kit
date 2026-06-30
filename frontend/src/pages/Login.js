import React, { useState } from 'react';
import { Form, Input, Button, message, Typography } from 'antd';
import { UserOutlined, LockOutlined } from '@ant-design/icons';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { colors } from '../theme';

const { Title, Text } = Typography;

const Login = () => {
  const [loading, setLoading] = useState(false);
  const { login } = useAuth();
  const navigate = useNavigate();

  const handleSubmit = async (values) => {
    setLoading(true);
    try {
      await login(values.username, values.password);
      navigate('/operations/trips');
    } catch {
      message.error('Invalid username or password');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      minHeight: '100vh',
      background: colors.bgBase,
      display: 'flex',
      alignItems: 'center',
      justifyContent: 'center',
    }}>
      <div style={{
        width: 380,
        padding: '40px 36px',
        background: colors.bgContainer,
        borderRadius: 12,
        border: `1px solid ${colors.border}`,
      }}>

        {/* Logo area */}
        <div style={{ textAlign: 'center', marginBottom: 36 }}>
          <div style={{
            width: 48,
            height: 48,
            background: colors.primary,
            borderRadius: 10,
            display: 'inline-flex',
            alignItems: 'center',
            justifyContent: 'center',
            marginBottom: 16,
          }}>
            <span style={{ fontSize: 22, color: colors.bgBase, fontWeight: 800 }}>O</span>
          </div>
          <Title level={4} style={{ color: colors.textPrimary, margin: 0 }}>
            Operations Platform
          </Title>
          <Text style={{ color: colors.textSecondary, fontSize: 13 }}>
            Sign in to your account
          </Text>
        </div>

        <Form layout="vertical" onFinish={handleSubmit} requiredMark={false}>
          <Form.Item
            name="username"
            rules={[{ required: true, message: 'Enter your username' }]}
          >
            <Input
              prefix={<UserOutlined style={{ color: colors.textSecondary }} />}
              placeholder="Username"
              size="large"
              style={{
                background: colors.bgBase,
                borderColor: colors.border,
                color: colors.textPrimary,
              }}
            />
          </Form.Item>

          <Form.Item
            name="password"
            rules={[{ required: true, message: 'Enter your password' }]}
          >
            <Input.Password
              prefix={<LockOutlined style={{ color: colors.textSecondary }} />}
              placeholder="Password"
              size="large"
              style={{
                background: colors.bgBase,
                borderColor: colors.border,
                color: colors.textPrimary,
              }}
            />
          </Form.Item>

          <Form.Item style={{ marginBottom: 0, marginTop: 8 }}>
            <Button
              type="primary"
              htmlType="submit"
              size="large"
              loading={loading}
              block
              style={{
                background: colors.primary,
                borderColor: colors.primary,
                color: colors.bgBase,
                fontWeight: 700,
                letterSpacing: '0.03em',
              }}
            >
              Sign In
            </Button>
          </Form.Item>
        </Form>
      </div>
    </div>
  );
};

export default Login;
