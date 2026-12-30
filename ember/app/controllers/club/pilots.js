import Controller from '@ember/controller';
import { inject as service } from '@ember/service';

import { task } from 'ember-concurrency';

export default class PilotsController extends Controller {
  @service ajax;

  club = null;
  removeUser = null;

  @(task(function* () {
    let clubId = this.club.id;
    yield this.ajax.request(`/api/clubs/${clubId}/members/${this.removeUser.id}`, { method: 'DELETE' });
    this.set('removeUser', null);
    this.set('model', yield this.ajax.request(`/api/users?club=${clubId}`));
  }).drop())
  removeTask;
}
