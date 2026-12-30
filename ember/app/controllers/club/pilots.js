import Controller from '@ember/controller';
import { inject as service } from '@ember/service';

import { task } from 'ember-concurrency';

export default class PilotsController extends Controller {
  @service ajax;

  club = null;
  removeUser = null;
  error = null;

  @(task(function* () {
    let clubId = this.club.id;

    try {
      yield this.ajax.request(`/api/clubs/${clubId}/members/${this.removeUser.id}`, { method: 'DELETE' });
      this.set('removeUser', null);
      this.set('error', null);
      this.set('model', yield this.ajax.request(`/api/users?club=${clubId}`));
    } catch (error) {
      this.set('removeUser', null);
      this.set('error', error);
    }
  }).drop())
  removeTask;
}
