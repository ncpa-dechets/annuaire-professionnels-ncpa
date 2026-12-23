/* Réglages de la page. C'est le seul fichier à modifier pour l'adapter au site de la collectivité.
   Les couleurs se changent en haut de css/style.css. */
const CONFIG = {
  // Courriel qui reçoit les demandes d'ajout, de correction ou de retrait. Vide : les liens correspondants sont masqués.
  contact: "",
  // Message affiché en haut de la page. Vide : pas de bandeau.
  bandeau: "Démonstration temporaire : informations réelles, en cours de vérification.",
  // Page « Sources et données personnelles » : responsable de l'annuaire et délégué à la protection des données (courriel ; vide : non affiché).
  responsable: "Communauté de communes Normandie-Cabourg-Pays d'Auge",
  delegue: "",
  // Distance à laquelle on propose aussi les professionnels voisins quand une commune est choisie (en km).
  rayon: 10,
  // Nombre de fiches affichées avant le bouton « Afficher la suite ».
  parPage: 40,
};
