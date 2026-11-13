import React, { useState } from "react";
import { Box, Button, Container, Paper, Stack, TextField, Typography } from "@mui/material";
import { loginUser, logoutUser } from "../../api/api";

const AdminLogin = () => {
  const [formData, setFormData] = useState({ email: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError("");
    setLoading(true);

    try {
      const result = await loginUser(formData);
      if (result.user?.role !== "admin") {
        await logoutUser();
        throw new Error("This account does not have administrator access.");
      }
      window.location.href = "/admin/dashboard";
    } catch (submitError) {
      setError(submitError.message || "Unable to sign in as administrator.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Container component="main" maxWidth="sm">
      <Box sx={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Paper elevation={8} sx={{ p: 4, width: "100%", borderRadius: 3 }}>
          <Typography component="h1" variant="h4" fontWeight="bold" mb={3}>
            Admin Login
          </Typography>
          <form onSubmit={handleSubmit}>
            <Stack spacing={3}>
              <TextField
                label="Email Address"
                type="email"
                value={formData.email}
                onChange={(event) => setFormData({ ...formData, email: event.target.value })}
                required
                fullWidth
              />
              <TextField
                label="Password"
                type="password"
                value={formData.password}
                onChange={(event) => setFormData({ ...formData, password: event.target.value })}
                required
                fullWidth
              />
              {error && <Typography color="error" role="alert">{error}</Typography>}
              <Button type="submit" variant="contained" disabled={loading} fullWidth>
                {loading ? "Signing in..." : "Sign In"}
              </Button>
              <Button href="/" type="button" fullWidth>
                Student Login
              </Button>
            </Stack>
          </form>
        </Paper>
      </Box>
    </Container>
  );
};

export default AdminLogin;
