export const colors = {
  bgBase: '#111827',
  bgContainer: '#1F2937',
  bgElevated: '#374151',
  border: '#374151',
  primary: '#E1C233',
  amber: '#F59E0B',
  textPrimary: '#F9FAFB',
  textSecondary: '#9CA3AF',
  success: '#10B981',
  error: '#EF4444',
  info: '#3B82F6',
};

import { theme } from 'antd';

// darkAlgorithm derives every secondary colour (alerts, tags, disabled text,
// hover states) for a dark background — without it Ant Design keeps light-mode
// pastels under white text, which made notices and tags unreadable.
export const antTheme = {
  algorithm: theme.darkAlgorithm,
  token: {
    colorPrimary: '#E1C233',
    colorBgBase: '#111827',
    colorBgContainer: '#1F2937',
    colorBgElevated: '#374151',
    colorBorder: '#374151',
    colorText: '#F9FAFB',
    colorTextSecondary: '#9CA3AF',
    colorTextPlaceholder: '#6B7280',
    borderRadius: 6,
    fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    fontSize: 13,
  },
};
