import { computed } from '@ember/object';
import Component from '@glimmer/component';
import { tracked } from '@glimmer/tracking';

export default class LayerSwitcherElement extends Component {
  @tracked highlighted = false;

  @computed('args.visible', 'highlighted')
  get dimmed() {
    return !this.args.visible && !this.highlighted;
  }
}
