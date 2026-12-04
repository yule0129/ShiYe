import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './legacy/App';
import './index.css';
import './legacy/index.css';
import './merged.css';

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
