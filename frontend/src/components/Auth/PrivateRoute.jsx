import React, { useEffect, useState } from "react";
import { Navigate } from "react-router-dom";
import { getCurrentUser } from "../../api/api";

// allowedRoles: array of allowed roles, e.g. ['admin'] or ['student']
const PrivateRoute = ({ allowedRoles, children }) => {
  const [status, setStatus] = useState("loading");
  const [user, setUser] = useState(null);

  useEffect(() => {
    getCurrentUser()
      .then((result) => {
        setUser(result.user);
        setStatus("authenticated");
      })
      .catch(() => setStatus("unauthenticated"));
  }, []);

  if (status === "loading") {
    return null;
  }
  if (status === "unauthenticated" || (allowedRoles && !allowedRoles.includes(user?.role))) {
    return <Navigate to="/" replace />;
  }
  return children;
};

export default PrivateRoute;
