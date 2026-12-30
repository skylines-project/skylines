import { inject as service } from '@ember/service';
import { isEmpty } from '@ember/utils';
import RSVP from 'rsvp';

import OAuth2PasswordGrant from 'ember-simple-auth/authenticators/oauth2-password-grant';

// Retries refresh_token inside makeRequest() so ESA keeps scheduling and
// emitting sessionDataUpdated. _refreshAccessToken is only started on wake
// when the access token is already expired.
export default class extends OAuth2PasswordGrant {
  @service account;
  @service session;

  clientId = 'skylines.aero';
  serverTokenEndpoint = '/api/oauth/token';
  serverTokenRevocationEndpoint = '/api/oauth/revoke';
  restoreWaitMs = 5000;
  requestTimeoutMs = 10000;
  retryBaseDelayMs = 1000;
  retryMaxDelayMs = 30000;

  init() {
    super.init(...arguments);
    this._activeToken = null;
    this._refreshPromise = null;
    this._refreshPromiseToken = null;
    this._retryWait = null;
    this._onOnline = () => this._onResume();
    this._onVisible = () => {
      if (document.visibilityState === 'visible') this._onResume();
    };
    window.addEventListener('online', this._onOnline);
    document.addEventListener('visibilitychange', this._onVisible);
    this.on('sessionDataUpdated', this, this._onSessionDataUpdated);
    this.session.on('invalidationSucceeded', this, this._onInvalidationSucceeded);
  }

  willDestroy() {
    window.removeEventListener('online', this._onOnline);
    document.removeEventListener('visibilitychange', this._onVisible);
    this.off('sessionDataUpdated', this, this._onSessionDataUpdated);
    this.session.off('invalidationSucceeded', this, this._onInvalidationSucceeded);
    this._wakeRetryWait();
    super.willDestroy(...arguments);
  }

  async authenticate() {
    this._activeToken = null;
    let data = await super.authenticate(...arguments);
    this._activeToken = data.refresh_token;
    await this.account.loadSettings(data.access_token);
    return data;
  }

  async restore(data) {
    this._activeToken = data.refresh_token;
    let originalAccessToken = data.access_token;
    let expired = !isEmpty(data.expires_at) && data.expires_at < Date.now();
    let pending = super.restore(...arguments);
    if (!expired) return this._withSettings(await pending);

    let winner = await RSVP.race([
      pending.then(
        r => ({ type: 'ok', r }),
        e => ({ type: 'error', e }),
      ),
      this._delay(this.restoreWaitMs).then(() => ({ type: 'timeout' })),
    ]);
    if (winner.type === 'timeout') {
      pending.catch(() => {});
      return data;
    }
    if (winner.type === 'error') throw winner.e;
    // Refresh loads settings via sessionDataUpdated; do not load them twice.
    if (winner.r.access_token !== originalAccessToken) return winner.r;
    return this._withSettings(winner.r);
  }

  async invalidate() {
    this._activeToken = null;
    this._wakeRetryWait();
    await super.invalidate(...arguments);
    this.account.clear();
  }

  makeRequest(url, data, headers = {}) {
    if (data.grant_type !== 'refresh_token') return this._httpMakeRequest(url, data, headers);
    return this._refreshWithRetry(url, data, headers);
  }

  _httpMakeRequest(url, data, headers) {
    return super.makeRequest(url, data, headers);
  }

  _refreshWithRetry(url, data, headers) {
    let token = data.refresh_token;
    if (this._refreshPromise && this._refreshPromiseToken === token) return this._refreshPromise;
    this._refreshPromiseToken = token;
    this._refreshPromise = this._loop(url, data, headers, token).finally(() => {
      if (this._refreshPromiseToken === token) this._refreshPromise = this._refreshPromiseToken = null;
    });
    return this._refreshPromise;
  }

  async _loop(url, data, headers, token) {
    for (let attempt = 1; ; attempt++) {
      if (this._activeToken !== token) throw new Error('refresh-aborted');
      try {
        let response = await this._timedRequest(url, Object.assign({}, data), headers);
        if (this._activeToken !== token) throw new Error('refresh-aborted');
        if (!isEmpty(response.refresh_token)) this._activeToken = response.refresh_token;
        return response;
      } catch (error) {
        if (this._activeToken !== token) throw error;
        if (this._isInvalidGrant(error)) {
          this.trigger('sessionDataInvalidated');
          throw error;
        }
        await this._wait(attempt);
      }
    }
  }

  _timedRequest(url, data, headers) {
    let request = this._httpMakeRequest(url, data, headers);
    request.catch(() => {});
    return RSVP.race([
      request,
      this._delay(this.requestTimeoutMs).then(() => {
        let error = new Error('token refresh timeout');
        error.timeout = true;
        throw error;
      }),
    ]);
  }

  _wait(attempt) {
    let delay = Math.min(this.retryBaseDelayMs * Math.pow(2, attempt - 1), this.retryMaxDelayMs);
    return new RSVP.Promise(resolve => {
      let timeout = setTimeout(() => {
        this._retryWait = null;
        resolve();
      }, delay);
      this._retryWait = { timeout, resolve };
    });
  }

  _wakeRetryWait() {
    if (!this._retryWait) return;
    clearTimeout(this._retryWait.timeout);
    let { resolve } = this._retryWait;
    this._retryWait = null;
    resolve();
  }

  _isInvalidGrant(error) {
    return Boolean(
      error &&
        error.status >= 400 &&
        error.status < 500 &&
        error.responseJSON &&
        error.responseJSON.error === 'invalid_grant',
    );
  }

  _isTransient(error) {
    if (!error || error.timeout || typeof error.status !== 'number') return true;
    return error.status >= 500 || error.status === 408 || error.status === 429;
  }

  _onInvalidationSucceeded() {
    this._activeToken = null;
    this._wakeRetryWait();
    this.account.clear();
  }

  _onSessionDataUpdated(data) {
    if (this.account.sessionData) return;
    RSVP.resolve()
      .then(() => this._withSettings(data))
      .catch(() => {});
  }

  _onResume() {
    if (isEmpty(this._activeToken)) return;
    if (this._retryWait) {
      this._wakeRetryWait();
      return;
    }
    if (this._refreshPromise) return;
    let auth = this.get('session.data.authenticated') || {};
    if (isEmpty(auth.refresh_token) || isEmpty(auth.expires_at) || auth.expires_at > Date.now()) return;
    this._refreshAccessToken(auth.expires_in, auth.refresh_token).catch(() => {});
  }

  _delay(ms) {
    return new RSVP.Promise(resolve => setTimeout(resolve, ms));
  }

  async _withSettings(data) {
    try {
      await this.account.loadSettings(data.access_token);
    } catch (error) {
      if (!this._isTransient(error)) throw error;
    }
    return data;
  }
}
