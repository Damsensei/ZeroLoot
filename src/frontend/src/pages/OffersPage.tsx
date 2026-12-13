export function OffersPage() {
  return (
    <section aria-labelledby="offers-title">
      <h1 id="offers-title">Offres</h1>
      <div className="card">
        <table className="table">
          <caption className="visually-hidden">Offres gratuites détectées</caption>
          <thead>
            <tr>
              <th scope="col">Titre</th>
              <th scope="col">Plateforme</th>
              <th scope="col">Type</th>
              <th scope="col">Fin de l’offre</th>
              <th scope="col">Statut</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td colSpan={5} className="empty">
                Aucune offre pour le moment. La découverte arrivera dans une prochaine phase.
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  );
}
