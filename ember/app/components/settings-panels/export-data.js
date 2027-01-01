import Component from '@glimmer/component';
import { inject as service } from '@ember/service';

import { task } from 'ember-concurrency';

export default class ExportData extends Component {
  @service ajax;
  @service intl;
  @service notifications;

  @(task(function* () {
    try {
      let data = yield this.ajax.request('/api/account/export');

      let blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' });
      let url = URL.createObjectURL(blob);
      let link = document.createElement('a');
      link.href = url;
      link.download = 'skylines-data-export.json';
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (error) {
      this.notifications.error(this.intl.t('export-data-error'));
    }
  }).drop())
  exportTask;
}
