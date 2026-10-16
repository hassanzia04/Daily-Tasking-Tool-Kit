import React, { createContext, useContext, useState, useEffect } from "react";
import api from "../api/axios";

const AuthContext = createContext(null);

export const AuthProvider = ({ children }) => {
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(localStorage.getItem("token"));
  const [loading, setLoading] = useState(true);

  // Checks if the login token is valid.
  useEffect(() => {
    if (token) {
      api.defaults.headers.common["Authorization"] = `Token ${token}`;
      api
        .get("/auth/me/")
        .then((res) => setUser(res.data))
        .catch((err) => {
          if (err.response?.status === 401) {
            localStorage.removeItem("token");
            setToken(null);
          }
        })
        .finally(() => setLoading(false));
    } else {
      setLoading(false);
    }
  }, [token]);

  const login = async (username, password) => {
    const res = await api.post("/auth/login/", { username, password });
    const { token: newToken, ...userData } = res.data;
    localStorage.setItem("token", newToken);
    api.defaults.headers.common["Authorization"] = `Token ${newToken}`;
    setToken(newToken);
    setUser(userData);
    return userData;
  };

  const logout = async () => {
    try {
      await api.post("/auth/logout/");
    } finally {
      localStorage.removeItem("token");
      delete api.defaults.headers.common["Authorization"];
      setToken(null);
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider value={{ user, token, login, logout, loading }}>
      {children}
    </AuthContext.Provider>
  );
};

export const useAuth = () => useContext(AuthContext);

// Role + department access for the logged-in user (backend enforces the same rules)
export const useAccess = () => {
  const { user } = useAuth();
  const departments = user?.departments || [];
  return {
    canEdit: !!user?.can_edit,
    isHod: !!user?.is_hod,
    // Admins (Admin tab): retire / reinstate drivers and vehicles
    isAdmin: !!user?.is_superuser,
    canAccessOperations: !!user?.can_access_operations,
    canAccessPreventive: !!user?.can_access_preventive,
    // KPI report: HOD and the users HOD picked; only HOD sets targets and access
    canViewKpis: !!user?.can_view_kpis,
    canManageKpis: !!user?.can_manage_kpis,
    // Outsourced Maintenance: only the maintenance plan, for their workshop's trucks
    isWorkshop: !!user?.is_workshop,
    workshop: user?.workshop || null,
    allDepartments: !!user?.all_departments,
    departments,
    // Departments this user may log trips for
    opsDepartments: departments.filter(d => d.logs_operations),
    // New drivers/vehicles default here when the user only has one department
    defaultDepartmentId: departments.length === 1 ? departments[0].id : undefined,
  };
};
