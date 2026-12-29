import { Workbench } from '../studio/app.js';
import { Ico, Sheet } from '../studio/shared.js';
import { navigation } from './routes.js';
import { studioFour } from './features/studio4.js';
import { artwork } from './features/artwork.js';
import { platform } from './platform.js';
import { registerPreview, highlightCode } from './preview.js';

const app = Vue.createApp({
  mixins: [platform, navigation, artwork, studioFour],
  template: '#platform-template',
  compilerOptions: { delimiters: ['[[', ']]'] },
  methods: { highlightCode },
});
app.component('workbench', Workbench);
app.component('ico', Ico);
app.component('sheet', Sheet);
registerPreview(app);
app.mount('#app');
