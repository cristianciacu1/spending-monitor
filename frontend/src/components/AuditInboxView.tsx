import { Link } from 'react-router';
import './AuditInboxView.css';

export function AuditInboxView() {
  return (
    <main className="audit-main">
      <header className="audit-header">
        <div className="audit-header-left">
          <h1 className="page-title">Audit Inbox</h1>
          <p className="audit-subtitle">
            Automated spending anomaly detection &amp; quick reviews
          </p>
        </div>
      </header>

      <section className="audit-empty-card" aria-label="Audit Inbox coming soon">
        <div className="badge-sage badge-sage-lg">Coming soon</div>
        <h2 className="audit-empty-title">Audit Inbox arrives in v2</h2>
        <p className="audit-empty-desc">
          Soon, Ledgerly will automatically flag recurring price increases,
          unusual spending spikes, and frequency anomalies after each statement
          upload so you can resolve them in a single tap.
        </p>
        <Link
          to="/dashboard"
          className="btn-primary"
          style={{ marginTop: 8, textDecoration: 'none' }}
        >
          Back to Dashboard
        </Link>
      </section>
    </main>
  );
}
