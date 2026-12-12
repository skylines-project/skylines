import { visit, click, currentURL } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { setupApplicationTest } from '../test-helpers';

module('Acceptance | login', function (hooks) {
  setupApplicationTest(hooks);

  const LOGIN_DROPDOWN = '[data-test-login-dropdown]';
  const LOGIN_DROPDOWN_TOGGLE = `${LOGIN_DROPDOWN} a`;
  const LOGIN_EMAIL = '[data-test-input="login-email"]';
  const REGISTER_LINK = '[data-test-register-link]';

  test('login dropdown form stays visible when fields are focused', async function (assert) {
    await visit('/');

    await click(LOGIN_DROPDOWN_TOGGLE);
    assert.dom(LOGIN_DROPDOWN).hasClass('open');

    await click(LOGIN_EMAIL);
    assert.dom(LOGIN_DROPDOWN).hasClass('open');
  });

  test('register link is visible in navbar when logged out', async function (assert) {
    await visit('/');

    assert.dom(REGISTER_LINK).exists('register link is visible in navbar');
    assert.dom(REGISTER_LINK).hasText('Register');
  });

  test('register link navigates to registration page', async function (assert) {
    await visit('/');

    await click(`${REGISTER_LINK} a`);
    assert.equal(currentURL(), '/users/new', 'navigated to registration page');
  });
});
