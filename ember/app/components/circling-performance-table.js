import Component from '@glimmer/component';

export default class CirclingPerformanceTable extends Component {
  get left() {
    return this.findBy('left');
  }

  get right() {
    return this.findBy('right');
  }

  get mixed() {
    return this.findBy('mixed');
  }

  get total() {
    return this.findBy('total');
  }

  findBy(direction) {
    return this.args.perf?.findBy('circlingDirection', direction);
  }
}
