import { useEffect } from 'react';
import { useBlocker } from 'react-router-dom';
import { Modal } from 'antd';

/**
 * Warns the user before they navigate away (in-app or browser) with unsaved changes.
 * @param {boolean} isDirty - true when there are unsaved changes
 * @param {string}  msg     - optional custom message body
 */
const useUnsavedWarning = (isDirty, msg = 'You have unsaved changes that will be lost.') => {
  // Block in-app navigation (React Router v6.7+)
  const blocker = useBlocker(
    ({ currentLocation, nextLocation }) =>
      isDirty && currentLocation.pathname !== nextLocation.pathname
  );

  useEffect(() => {
    if (blocker.state === 'blocked') {
      Modal.confirm({
        title: 'Unsaved Changes',
        content: msg,
        okText: 'Leave without saving',
        cancelText: 'Stay on this page',
        okButtonProps: { danger: true },
        onOk: () => blocker.proceed(),
        onCancel: () => blocker.reset(),
      });
    }
  }, [blocker, msg]);

  // Block browser refresh / tab close
  useEffect(() => {
    const handler = (e) => {
      if (isDirty) {
        e.preventDefault();
        e.returnValue = '';
      }
    };
    window.addEventListener('beforeunload', handler);
    return () => window.removeEventListener('beforeunload', handler);
  }, [isDirty]);
};

export default useUnsavedWarning;
