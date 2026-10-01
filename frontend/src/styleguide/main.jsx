import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';

import '../design/design.css';
import './styleguide.css';
import Styleguide from './Styleguide.jsx';

createRoot(document.getElementById('root')).render(
  <StrictMode>
    <Styleguide />
  </StrictMode>,
);
