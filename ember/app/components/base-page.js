import { inject as service } from '@ember/service';
import Component from '@glimmer/component';

export default class BasePageComponent extends Component {
  @service version;

  constructor() {
    super(...arguments);
    this.version.load();
  }

  get currentYear() {
    return new Date().getFullYear();
  }
}
