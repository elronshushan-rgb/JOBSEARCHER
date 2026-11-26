import { NavLink, Navigate, Route, Routes } from 'react-router-dom';
import { t } from './i18n';
import UploadPage from './pages/UploadPage';
import ProfilePage from './pages/ProfilePage';
import ResultsPage from './pages/ResultsPage';
import DeleteAllButton from './components/DeleteAllButton';
import StatusBanner from './components/StatusBanner';
import ErrorBoundary from './components/ErrorBoundary';

export default function App() {
  return (
    <>
      <a className="skip-link" href="#main">{t('app.skipToContent')}</a>
      <header className="app-header">
        <h1>{t('app.title')}</h1>
        <nav className="app-nav" aria-label={t('app.title')}>
          <NavLink to="/upload">{t('nav.upload')}</NavLink>
          <NavLink to="/profile">{t('nav.profile')}</NavLink>
          <NavLink to="/results">{t('nav.results')}</NavLink>
        </nav>
        <div className="app-header__end">
          <DeleteAllButton />
        </div>
      </header>
      <main id="main" className="app-main stack">
        <StatusBanner />
        <ErrorBoundary>
        <Routes>
          <Route path="/" element={<Navigate to="/upload" replace />} />
          <Route path="/upload" element={<UploadPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/results" element={<ResultsPage />} />
          <Route path="*" element={<Navigate to="/upload" replace />} />
        </Routes>
        </ErrorBoundary>
      </main>
    </>
  );
}
