export function DashboardPage() {
  return (
    <section aria-labelledby="dashboard-title">
      <h1 id="dashboard-title">Tableau de bord</h1>
      <div className="grid">
        <article className="card stat">
          <h2>Offres actives</h2>
          <p className="stat-value">0</p>
        </article>
        <article className="card stat">
          <h2>Plateformes</h2>
          <p className="stat-value">0</p>
          <p className="muted">Aucune plateforme configurée.</p>
        </article>
        <article className="card stat">
          <h2>Dernier scan</h2>
          <p className="stat-value">jamais</p>
        </article>
      </div>
      <p className="alert alert-info">
        La découverte des offres gratuites arrivera dans une prochaine phase. Ce tableau de bord affichera alors les
        offres actives par plateforme.
      </p>
    </section>
  );
}
