import Service, { inject as service } from '@ember/service';
import { tracked } from '@glimmer/tracking';

import { task } from 'ember-concurrency';

export default class VersionService extends Service {
  @service ajax;

  @tracked version = null;

  load() {
    if (this.version !== null) {
      return;
    }
    return this.loadTask.perform();
  }

  @(task(function* () {
    try {
      let data = yield this.ajax.request('/api/version');
      this.version = data.version;
    } catch (error) {
      // Footer simply omits the version when the endpoint is unavailable.
    }
  }).drop())
  loadTask;
}
