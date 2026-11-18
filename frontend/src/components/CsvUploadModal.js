import React, { useState, useRef } from 'react';
import { Modal, Button, Table, Space, Alert, Typography, Tag } from 'antd';
import { DownloadOutlined, UploadOutlined, CheckCircleOutlined } from '@ant-design/icons';
import { colors } from '../theme';

const { Text } = Typography;

function parseCSV(text) {
  const lines = text.trim().split(/\r?\n/);
  if (lines.length < 2) return [];
  const headers = lines[0].split(',').map(h => h.trim().replace(/^"|"$/g, ''));
  return lines.slice(1).filter(l => l.trim()).map(line => {
    const values = [];
    let current = '';
    let inQuotes = false;
    for (const ch of line) {
      if (ch === '"') { inQuotes = !inQuotes; }
      else if (ch === ',' && !inQuotes) { values.push(current); current = ''; }
      else { current += ch; }
    }
    values.push(current);
    const row = {};
    headers.forEach((h, i) => {
      row[h] = (values[i] || '').trim().replace(/^"|"$/g, '');
    });
    return row;
  });
}

// columns: [{ key, label, required?, hint? }]   note: optional extra explanation under the columns
const CsvUploadModal = ({ title, columns, note, onUpload, open, onClose }) => {
  const [rows, setRows] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [result, setResult] = useState(null);
  const fileRef = useRef();

  const handleClose = () => {
    setRows(null);
    setResult(null);
    onClose();
  };

  const downloadTemplate = () => {
    const header = columns.map(c => c.key).join(',');
    const example = columns.map(c => c.hint || '').join(',');
    const blob = new Blob([header + '\n' + example + '\n'], { type: 'text/csv' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${title.replace(/\s+/g, '_').toLowerCase()}_template.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleFile = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      const parsed = parseCSV(ev.target.result);
      if (parsed.length === 0) {
        setRows([]);
      } else {
        setRows(parsed);
        setResult(null);
      }
    };
    reader.readAsText(file);
    e.target.value = '';
  };

  const handleSubmit = async () => {
    setUploading(true);
    try {
      const res = await onUpload(rows);
      setResult(res);
    } catch {
      setResult({ created: 0, errors: [{ row: '—', message: 'Server error. Check the data and try again.' }] });
    } finally {
      setUploading(false);
    }
  };

  const previewCols = columns.map(c => ({
    title: <Text style={{ fontSize: 11, color: colors.textSecondary }}>{c.key}</Text>,
    dataIndex: c.key,
    key: c.key,
    ellipsis: true,
    render: v => <Text style={{ fontSize: 12 }}>{v}</Text>,
  }));

  return (
    <Modal
      title={<Text style={{ color: colors.textPrimary }}>{title}</Text>}
      open={open}
      onCancel={handleClose}
      width={700}
      styles={{ body: { padding: '20px 24px' } }}
      footer={
        result ? (
          <Button type="primary" onClick={handleClose}>Done</Button>
        ) : (
          <Space>
            <Button onClick={handleClose}>Cancel</Button>
            {rows?.length > 0 && (
              <Button type="primary" loading={uploading} onClick={handleSubmit}>
                Import {rows.length} row{rows.length !== 1 ? 's' : ''}
              </Button>
            )}
          </Space>
        )
      }
    >
      {!result ? (
        <div>
          {/* Step 1: Template */}
          <div style={{
            background: colors.bgBase,
            border: `1px solid ${colors.border}`,
            borderRadius: 8,
            padding: 16,
            marginBottom: 16,
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
              <Text style={{ color: colors.textPrimary, fontWeight: 600 }}>
                1 — Download the template
              </Text>
              <Button size="small" icon={<DownloadOutlined />} onClick={downloadTemplate}>
                Download CSV Template
              </Button>
            </div>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
              {columns.map(c => (
                <div key={c.key} style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                  background: colors.bgContainer,
                  border: `1px solid ${colors.border}`,
                  borderRadius: 4,
                  padding: '3px 8px',
                }}>
                  <Text style={{ color: colors.textPrimary, fontSize: 12, fontFamily: 'monospace' }}>{c.key}</Text>
                  {c.required && <Tag color="red" style={{ fontSize: 10, padding: '0 3px', margin: 0, lineHeight: '16px' }}>req</Tag>}
                  {c.hint && (
                    <Text style={{ color: colors.textSecondary, fontSize: 11 }}>— {c.hint}</Text>
                  )}
                </div>
              ))}
            </div>
            {note && (
              <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block', marginTop: 10 }}>{note}</Text>
            )}
          </div>

          {/* Step 2: Upload */}
          <div style={{ marginBottom: 16 }}>
            <Text style={{ color: colors.textPrimary, fontWeight: 600, display: 'block', marginBottom: 8 }}>
              2 — Upload your filled CSV
            </Text>
            <input ref={fileRef} type="file" accept=".csv,.txt" style={{ display: 'none' }} onChange={handleFile} />
            <div
              onClick={() => fileRef.current?.click()}
              style={{
                border: `2px dashed ${rows ? colors.primary : colors.border}`,
                borderRadius: 8,
                padding: '20px 16px',
                textAlign: 'center',
                cursor: 'pointer',
                background: colors.bgBase,
                transition: 'border-color 0.2s',
              }}
            >
              <UploadOutlined style={{ fontSize: 22, color: colors.textSecondary, marginBottom: 6, display: 'block' }} />
              <Text style={{ color: colors.textSecondary, fontSize: 13 }}>
                {rows ? `${rows.length} row${rows.length !== 1 ? 's' : ''} loaded — click to replace` : 'Click to select a CSV file'}
              </Text>
            </div>
          </div>

          {/* Preview */}
          {rows && rows.length > 0 && (
            <div>
              <Text style={{ color: colors.textSecondary, fontSize: 12, display: 'block', marginBottom: 6 }}>
                Preview (first {Math.min(rows.length, 5)} of {rows.length} rows)
              </Text>
              <Table
                dataSource={rows.slice(0, 5).map((r, i) => ({ ...r, _key: i }))}
                columns={previewCols}
                rowKey="_key"
                size="small"
                pagination={false}
                scroll={{ x: true }}
                style={{ background: colors.bgContainer, borderRadius: 6, overflow: 'hidden' }}
              />
            </div>
          )}
          {rows?.length === 0 && (
            <Alert message="No data rows found in the file. Check the format." type="warning" showIcon />
          )}
        </div>
      ) : (
        /* Result screen */
        <div>
          <div style={{ textAlign: 'center', paddingBottom: 20 }}>
            <CheckCircleOutlined style={{ fontSize: 44, color: colors.success, display: 'block', marginBottom: 10 }} />
            <Text style={{ color: colors.textPrimary, fontSize: 18, fontWeight: 700 }}>
              {result.created} record{result.created !== 1 ? 's' : ''} created
            </Text>
            {result.updated > 0 && (
              <Text style={{ color: colors.textSecondary, fontSize: 14, display: 'block', marginTop: 4 }}>
                {result.updated} existing record{result.updated !== 1 ? 's' : ''} updated
              </Text>
            )}
          </div>
          {result.errors?.length > 0 && (
            <div>
              <Text style={{ color: colors.error, fontWeight: 600, display: 'block', marginBottom: 8 }}>
                {result.errors.length} row{result.errors.length !== 1 ? 's' : ''} skipped:
              </Text>
              <div style={{ maxHeight: 240, overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 4 }}>
                {result.errors.map((e, i) => (
                  <Alert
                    key={i}
                    message={<Text style={{ fontSize: 12 }}>Row {e.row}: {e.message}</Text>}
                    type="error"
                    showIcon
                  />
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </Modal>
  );
};

export default CsvUploadModal;
