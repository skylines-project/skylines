import { visit, click, currentURL, waitFor, settled } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { currentSession } from 'ember-simple-auth/test-support';

import { setupApplicationTest } from '../test-helpers';
import { authenticateAs } from '../test-helpers/auth';

module('Acceptance | login', function (hooks) {
  setupApplicationTest(hooks);

  const LOGIN_DROPDOWN = '[data-test-login-dropdown]';
  const LOGIN_DROPDOWN_TOGGLE = `${LOGIN_DROPDOWN} a`;
  const LOGIN_EMAIL = '[data-test-input="login-email"]';
  const REGISTER_LINK = '[data-test-register-link]';
  const USER_MENU_DROPDOWN = '[data-test-user-menu-dropdown]';
  const USER_MENU_TOGGLE = `${USER_MENU_DROPDOWN} [data-test-toggle]`;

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

  test('header shows Register/Login after logout', async function (assert) {
    let { server } = this;

    let user = server.create('user', {
      firstName: 'Jane',
      lastName: 'Doe',
      email: 'jane@doe.com',
    });

    await authenticateAs(user);
    await visit('/');

    assert.ok(currentSession().isAuthenticated, 'user is authenticated');
    assert.dom(USER_MENU_TOGGLE).exists('user menu is visible when logged in');
    assert.dom(USER_MENU_TOGGLE).hasText('Jane Doe', 'user name is shown in menu');
    assert.dom(REGISTER_LINK).doesNotExist('register link is hidden when logged in');
    assert.dom(LOGIN_DROPDOWN).doesNotExist('login dropdown is hidden when logged in');

    await click(USER_MENU_TOGGLE);
    await waitFor(`${USER_MENU_DROPDOWN} [role="menu"]`);

    let logoutLink = document.querySelector(`${USER_MENU_DROPDOWN} [role="menu"] a[href="#"]`);
    await click(logoutLink);
    await settled();

    assert.notOk(currentSession().isAuthenticated, 'user is logged out');
    assert.dom(USER_MENU_DROPDOWN).doesNotExist('user menu is hidden after logout');
    assert.dom(REGISTER_LINK).exists('register link is visible after logout');
    assert.dom(LOGIN_DROPDOWN).exists('login dropdown is visible after logout');
  });
});
