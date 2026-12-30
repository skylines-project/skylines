import { settled, waitUntil } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { run } from '@ember/runloop';
import RSVP from 'rsvp';

import { setupTest } from '../test-helpers';

function httpError(status, body) {
  let error = new Error(`HTTP ${status}`);
  error.status = status;
  error.responseJSON = body;
  return error;
}

function sessionData(overrides = {}) {
  return {
    access_token: 'access-token',
    expires_in: 900,
    expires_at: Date.now() + 60 * 60 * 1000,
    refresh_token: 'refresh-token',
    ...overrides,
  };
}

module('Authenticator | oauth2', function (hooks) {
  setupTest(hooks);

  hooks.beforeEach(function () {
    this.authenticator = this.owner.lookup('authenticator:oauth2');
    this.session = this.owner.lookup('service:session');
    this.account = this.owner.lookup('service:account');
    this.ajax = this.owner.lookup('service:ajax');

    this.authenticator.restoreWaitMs = 30;
    this.authenticator.requestTimeoutMs = 20;
    this.authenticator.retryBaseDelayMs = 5;
    this.authenticator.retryMaxDelayMs = 20;

    this.account.clear();
    this.settingsCalls = 0;
    this.account.loadSettings = accessToken => {
      this.settingsCalls += 1;
      this.lastSettingsToken = accessToken;
      let result = { id: 1, name: 'Jane Doe' };
      this.account._sessionData = result;
      return RSVP.resolve(result);
    };

    this.refreshCalls = 0;
    this.refreshImpl = () => RSVP.reject(httpError(500, { error: 'server_error' }));
    this.authenticator._httpMakeRequest = (url, data) => {
      if (String(url).indexOf('revoke') !== -1) return RSVP.resolve({});
      this.refreshCalls += 1;
      return this.refreshImpl(url, data);
    };

    this.visibilityDescriptor = Object.getOwnPropertyDescriptor(document, 'visibilityState');
  });

  hooks.afterEach(async function () {
    if (this.visibilityDescriptor) {
      Object.defineProperty(document, 'visibilityState', this.visibilityDescriptor);
    } else {
      try {
        delete document.visibilityState;
      } catch (_e) {
        // ignore
      }
    }
    try {
      await this.authenticator.invalidate();
    } catch (_e) {
      // revoke may fail when there was never a stored session
    }
    try {
      await this.session.invalidate();
    } catch (_e) {
      // already signed out
    }
    await settled();
  });

  async function setupSession(owner, data) {
    let authenticator = owner.lookup('authenticator:oauth2');
    let session = owner.lookup('service:session');
    let expiresAt = data.expires_at;
    if (!expiresAt || expiresAt < Date.now()) {
      expiresAt = Date.now() + 60 * 60 * 1000;
    }
    // restore() is the public path that records the active refresh token
    await authenticator.restore({ ...data, expires_at: expiresAt });
    await session.session._setup('authenticator:oauth2', data, true);
  }

  function succeedRefresh(accessToken = 'new-access') {
    return RSVP.resolve({
      access_token: accessToken,
      expires_in: 900,
      refresh_token: 'refresh-token',
    });
  }

  test('retries a transient failure then recovers into the session and ajax headers', async function (assert) {
    let failures = 2;
    this.refreshImpl = () => {
      if (failures-- > 0) return RSVP.reject(httpError(503, { error: 'unavailable' }));
      return succeedRefresh('recovered-access');
    };

    await setupSession(this.owner, sessionData({ expires_at: 1 }));
    this.authenticator._refreshAccessToken(900, 'refresh-token').catch(() => {});

    await waitUntil(() => this.session.get('data.authenticated.access_token') === 'recovered-access', {
      timeout: 2000,
    });
    assert.equal(this.ajax.headers.Authorization, 'Bearer recovered-access');
    assert.ok(this.refreshCalls >= 3);
  });

  test('a 404 during reload keeps the stored session', async function (assert) {
    this.refreshImpl = () => RSVP.reject(httpError(404, { error: 'not_found' }));
    let data = await this.authenticator.restore(sessionData({ access_token: 'old-access', expires_at: 1 }));
    assert.equal(data.access_token, 'old-access');
    assert.ok(this.refreshCalls >= 1);
  });

  test('a hung refresh does not block restore or a later renewal', async function (assert) {
    let resolveHang;
    this.refreshImpl = () => new RSVP.Promise(resolve => (resolveHang = resolve));

    let started = Date.now();
    let data = await this.authenticator.restore(sessionData({ access_token: 'old-access', expires_at: 1 }));
    assert.ok(Date.now() - started < 1000);
    assert.equal(data.access_token, 'old-access');

    await setupSession(this.owner, data);
    this.refreshImpl = () => succeedRefresh('after-hang');
    let renewed = await this.authenticator._refreshAccessToken(900, 'refresh-token');
    assert.equal(renewed.access_token, 'after-hang');
    resolveHang(succeedRefresh('late'));
  });

  test('invalid_grant on reload signs the user out', async function (assert) {
    this.refreshImpl = () => RSVP.reject(httpError(401, { error: 'invalid_grant' }));
    await assert.rejects(this.authenticator.restore(sessionData({ expires_at: 1 })));
    assert.equal(this.refreshCalls, 1);
  });

  test('invalid_grant in an open tab signs out and clears the account', async function (assert) {
    await setupSession(this.owner, sessionData());
    this.account._sessionData = { id: 1, name: 'Jane Doe' };
    this.refreshImpl = () => RSVP.reject(httpError(401, { error: 'invalid_grant' }));
    await assert.rejects(this.authenticator._refreshAccessToken(900, 'refresh-token'));
    await settled();

    assert.notOk(this.session.get('isAuthenticated'));
    assert.notOk(this.account.sessionData);
  });

  test('settings 401 on an unexpired token signs out; settings 503 does not', async function (assert) {
    this.account.loadSettings = () =>
      new RSVP.Promise((_resolve, reject) => {
        run.next(() => reject(httpError(401, { error: 'invalid-token' })));
      });
    await assert.rejects(this.authenticator.restore(sessionData()));

    this.account.clear();
    this.refreshImpl = () => succeedRefresh('fresh-access');
    this.account.loadSettings = () =>
      new RSVP.Promise((_resolve, reject) => {
        run.next(() => reject(httpError(503, { error: 'unavailable' })));
      });
    let data = await this.authenticator.restore(sessionData({ expires_at: 1 }));
    await settled();
    assert.equal(data.access_token, 'fresh-access');
    assert.notOk(this.account.sessionData);
  });

  test('sign-out in this tab drops an in-flight renewal', async function (assert) {
    let resolveRequest;
    this.refreshImpl = () => new RSVP.Promise(resolve => (resolveRequest = resolve));
    await setupSession(this.owner, sessionData());
    let refreshPromise = this.authenticator._refreshAccessToken(900, 'refresh-token');
    await this.session.invalidate();
    await settled();

    let updated = false;
    this.authenticator.one('sessionDataUpdated', () => (updated = true));
    resolveRequest(await succeedRefresh('should-not-apply'));
    await assert.rejects(refreshPromise);
    assert.notOk(updated);
    assert.notOk(this.session.get('isAuthenticated'));
  });

  test('sign-out in another tab drops an in-flight renewal', async function (assert) {
    let resolveRequest;
    this.refreshImpl = () => new RSVP.Promise(resolve => (resolveRequest = resolve));
    await setupSession(this.owner, sessionData());
    let refreshPromise = this.authenticator._refreshAccessToken(900, 'refresh-token');
    await this.session.session._clear(true);
    await settled();

    let updated = false;
    this.authenticator.one('sessionDataUpdated', () => (updated = true));
    resolveRequest(await succeedRefresh('should-not-apply'));
    await assert.rejects(refreshPromise);
    assert.notOk(updated);
    assert.notOk(this.account.sessionData);
  });

  test('a late renewal for an old login does not overwrite a new login', async function (assert) {
    let resolveOld;
    this.refreshImpl = () => new RSVP.Promise(resolve => (resolveOld = resolve));
    await setupSession(this.owner, sessionData());
    let oldRefresh = this.authenticator._refreshAccessToken(900, 'refresh-token');

    let resolvePassword;
    this.refreshImpl = (_url, data) => {
      if (data.grant_type === 'password') {
        return new RSVP.Promise(resolve => (resolvePassword = resolve));
      }
      return succeedRefresh('unexpected');
    };

    let authPromise = this.session.authenticate('authenticator:oauth2', 'b@example.com', 'secret');
    await waitUntil(() => Boolean(resolvePassword), { timeout: 1000 });

    let leaked = false;
    this.authenticator.one('sessionDataUpdated', () => (leaked = true));
    resolveOld(await succeedRefresh('user-a-late'));
    await assert.rejects(oldRefresh);
    assert.notOk(leaked);

    resolvePassword({
      access_token: 'user-b-access',
      expires_in: 900,
      refresh_token: 'refresh-token-b',
    });
    await authPromise;
    assert.equal(this.session.get('data.authenticated.access_token'), 'user-b-access');
  });

  test('coming online renews when a retry is waiting', async function (assert) {
    this.authenticator.retryBaseDelayMs = 60000;
    this.authenticator.retryMaxDelayMs = 60000;
    this.refreshImpl = () => RSVP.reject(new TypeError('offline'));
    await setupSession(this.owner, sessionData());
    this.authenticator._refreshAccessToken(900, 'refresh-token').catch(() => {});
    await waitUntil(() => this.refreshCalls >= 1, { timeout: 1000 });

    let callsBefore = this.refreshCalls;
    this.refreshImpl = () => succeedRefresh('online-access');
    window.dispatchEvent(new Event('online'));
    await waitUntil(() => this.session.get('data.authenticated.access_token') === 'online-access', {
      timeout: 1000,
    });
    assert.ok(this.refreshCalls > callsBefore);
  });

  test('becoming visible renews an expired token', async function (assert) {
    await setupSession(this.owner, sessionData({ expires_at: 1 }));
    this.refreshImpl = () => succeedRefresh('visible-access');

    Object.defineProperty(document, 'visibilityState', {
      configurable: true,
      get: () => 'visible',
    });
    document.dispatchEvent(new Event('visibilitychange'));
    await waitUntil(() => this.session.get('data.authenticated.access_token') === 'visible-access', {
      timeout: 1000,
    });
    assert.equal(this.ajax.headers.Authorization, 'Bearer visible-access');
  });

  test('concurrent renewals share one HTTP request', async function (assert) {
    let resolveRequest;
    this.refreshImpl = () => new RSVP.Promise(resolve => (resolveRequest = resolve));
    await setupSession(this.owner, sessionData());
    let first = this.authenticator._refreshAccessToken(900, 'refresh-token');
    let second = this.authenticator._refreshAccessToken(900, 'refresh-token');
    assert.equal(this.refreshCalls, 1);

    resolveRequest(await succeedRefresh('shared-access'));
    let [a, b] = await RSVP.all([first, second]);
    assert.equal(a.access_token, b.access_token);
  });

  test('a successful refresh during restore loads settings exactly once', async function (assert) {
    this.refreshImpl = () => succeedRefresh('fresh-access');
    this.settingsCalls = 0;
    let data = await this.authenticator.restore(sessionData({ expires_at: 1 }));
    await settled();
    assert.equal(data.access_token, 'fresh-access');
    assert.equal(this.settingsCalls, 1);
    assert.equal(this.lastSettingsToken, 'fresh-access');
  });
});
