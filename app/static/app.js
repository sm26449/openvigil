// Intrarea interfetei: importa modulele pe ecrane (app/static/js/) si porneste aplicatia.
// Nucleul (00-core) nu depinde de niciun ecran si se evalueaza primul; restul se pot referi
// incrucisat (legaturi vii), starea scrisa din mai multe module sta in js/state.js.
import './js/00-core.js';
import './js/05-navigare.js';
import './js/10-live.js';
import './js/15-flux.js';
import './js/20-hd.js';
import './js/21-panou.js';
import './js/24-harta-metrica.js';
import './js/25-harta.js';
import './js/26-harta-calibrare.js';
import './js/27-harta-limita.js';
import './js/30-redare.js';
import './js/40-evenimente.js';
import './js/44-partajare.js';
import './js/45-fisa.js';
import './js/46-reid.js';
import './js/47-verifica-export.js';
import './js/48-cauta.js';
import './js/49-semantic-review.js';
import './js/50-camere.js';
import './js/60-setari.js';
import './js/61-sunete.js';
import './js/62-simulare-retentie.js';
import './js/63-foc.js';
import './js/65-program.js';
import './js/70-ai.js';
import './js/75-adnotare.js';
import './js/76-banc.js';
import { loadCameras } from './js/10-live.js';
import { routeHash } from './js/05-navigare.js';
import { verificaAbsenta } from './js/40-evenimente.js';

// toate modulele si-au pus handlerele cand ajungem aici: marcam documentul ca „gata” (testele
// si orice script extern asteapta atributul in loc sa ghiceasca dupa timp)
document.documentElement.dataset.gata = '1';
// „Cât ai lipsit” dupa camere: rezumatul are nevoie de numele lor
loadCameras().then(routeHash).then(verificaAbsenta).finally(() => { document.documentElement.dataset.gata = '2'; });
