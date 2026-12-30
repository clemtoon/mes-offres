// Couleurs de nuit de 2 h à 8 h, comme EasyList. Fichier à part, chargé en premier : la page ne s'affiche jamais dans les mauvaises couleurs
const habiller = () => { const h = new Date().getHours(); document.documentElement.classList.toggle('nuit', h >= 2 && h < 8); };
habiller();
