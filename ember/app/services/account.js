import { computed, getProperties } from '@ember/object';
import Service, { inject as service } from '@ember/service';
import { tracked } from '@glimmer/tracking';

import { task } from 'ember-concurrency';

export default class AccountService extends Service {
  @service ajax;
  @service session;

  @tracked _sessionData = null;

  // Classic computed getters keep `computed('account.user'/'account.club')`
  // chains in classic components alive; plain native getters would break them.
  @computed('_sessionData')
  get sessionData() {
    return this._sessionData;
  }

  @computed('sessionData.{id,name}')
  get user() {
    let sessionData = this.sessionData;
    if (sessionData) {
      return getProperties(sessionData, 'id', 'name');
    }
  }

  @computed('sessionData.club')
  get club() {
    return this.sessionData?.club;
  }

  clear() {
    this._sessionData = null;
  }

  async loadSettings(accessToken) {
    let result = await this.loadSettingsTask.perform(accessToken);
    this._sessionData = result;
    return result;
  }

  @(task(function* (accessToken) {
    let headers = {};
    if (accessToken) {
      headers['Authorization'] = `Bearer ${accessToken}`;
    }

    return yield this.ajax.request('/api/settings', { headers });
  }).restartable())
  loadSettingsTask;
}
