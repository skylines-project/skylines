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

  // Write through to the tracked field: `set('club', …)` on the getter-only
  // computed property would clobber it (ember-source clobberSet) and detach
  // club from _sessionData. When settings have not loaded yet, skip the local
  // write: spreading null would fabricate a phantom sessionData object, making
  // the user CP truthy and blocking the authenticator's settings-reload guard.
  // The eventual loadSettings() picks up the server-side change.
  setClub(club) {
    if (this._sessionData) {
      this._sessionData = { ...this._sessionData, club };
    }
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
