import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { PreviewProvider } from './PreviewProvider';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode><PreviewProvider><App /></PreviewProvider></React.StrictMode>,
);
