import Component from '@ember/component';
import { action } from '@ember/object';

import QRious from 'qrious';

export default class QrCode extends Component {
  tagName = '';

  value = null;
  size = 200;
  qr = null;

  @action
  draw(element) {
    if (!this.value) return;

    this.qr = new QRious({
      element,
      value: this.value,
      size: this.size,
      level: 'M',
    });
  }
}
