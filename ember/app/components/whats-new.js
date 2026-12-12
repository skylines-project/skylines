import Component from '@glimmer/component';

export default class WhatsNewComponent extends Component {
  get hasItems() {
    let items = this.args.latest && this.args.latest.items;
    return Array.isArray(items) && items.length > 0;
  }
}
