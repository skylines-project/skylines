import Route from '@ember/routing/route';
import { inject as service } from '@ember/service';

export default class IndexRoute extends Route {
  @service ajax;

  async model() {
    try {
      return await this.ajax.request('/api/changelog');
    } catch (error) {
      return { latest: null };
    }
  }
}
