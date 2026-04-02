import React, { useState } from 'react';
import { useEhr } from '../context/EhrContext';

const LoginPage = () => {
  const { login, authUsers } = useEhr();
  const [username, setUsername] = useState('superadmin');
  const [password, setPassword] = useState('Admin@123');
  const [error, setError] = useState('');

  const onSubmit = (event) => {
    event.preventDefault();
    const result = login(username, password);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setError('');
  };

  return (
    <div className="login-shell">
      <div className="login-card">
        <h1>MedBay HMS</h1>
        <p>Prototype secure role login (local database mode)</p>
        <form onSubmit={onSubmit} className="login-form">
          <label htmlFor="username">Username</label>
          <input id="username" value={username} onChange={(event) => setUsername(event.target.value)} />
          <label htmlFor="password">Password</label>
          <input
            id="password"
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
          />
          <button type="submit" className="action-btn">Login</button>
        </form>
        {error ? <p className="inline-error">{error}</p> : null}
        <div className="login-hints">
          <strong>Demo Credentials</strong>
          <ul>
            {authUsers.map((user) => (
              <li key={user.username}>{user.username} / {user.password} ({user.role})</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
};

export default LoginPage;
