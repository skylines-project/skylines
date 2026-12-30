import Route from '@ember/routing/route';
import { inject as service } from '@ember/service';

export default class EditRoute extends Route {
  @service ajax;

  async model() {
    let club = this.modelFor('club');
    let { users } = await this.ajax.request(`/api/users?club=${club.id}`);
    return users;
  }

  setupController(controller, model) {
    super.setupController(...arguments);
    controller.set('club', this.controllerFor('club').get('model'));
    controller.set('members', model);
  }
}
