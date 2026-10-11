import React from 'react';
import ReactDOM from 'react-dom/client';
import App from './App';
import { FreightProvider } from './FreightProvider';
import './styles.css';

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode><FreightProvider><App /></FreightProvider></React.StrictMode>,
);
