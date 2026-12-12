import Route from '@ember/routing/route';
import { inject as service } from '@ember/service';

export default class ChangelogRoute extends Route {
  @service ajax;

  model() {
    return this.ajax.request('/api/changelog');
  }
}
