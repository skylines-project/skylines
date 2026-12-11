import Component from '@glimmer/component';

export default class BasePageComponent extends Component {
  get currentYear() {
    return new Date().getFullYear();
  }
}
