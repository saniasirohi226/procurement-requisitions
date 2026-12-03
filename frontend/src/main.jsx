import React from 'react';
import ReactDOM from 'react-dom/client';
import './theme/theme';
import './notifications/notify';
import './index.css';
import { ThemeProvider } from './theme/ThemeContext';
import App from './App';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ThemeProvider>
      <App />
    </ThemeProvider>
  </React.StrictMode>
);
