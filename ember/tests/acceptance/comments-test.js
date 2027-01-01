import { click, fillIn, settled, waitFor, visit } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { defer } from 'rsvp';

import * as MockFlight from 'skylines/mirage/vcr/flights/87296';

import { setupApplicationTest } from '../test-helpers';
import { authenticateAs } from '../test-helpers/auth';

module('Acceptance | Comments', function (hooks) {
  setupApplicationTest(hooks);

  module('unauthenticated', function () {
    test('shows existing comments', async function (assert) {
      this.server.get('/api/flights/87296/json', MockFlight.JSON);
      this.server.get('/api/flights/87296', MockFlight.EXTENDED);

      await visit('/flights/87296');
      await click('[data-test-sidebar-tab="comments"]');
      assert.dom('[data-test-comment]').exists({ count: 1 });
      assert.dom('[data-test-comment]').hasText('Jane Doe:\xa0 8-o');
      assert.dom('[data-test-add-comment]').doesNotExist();
    });
  });

  module('authenticated', function (hooks) {
    hooks.beforeEach(async function () {
      this.user = this.server.create('user', {
        firstName: 'John',
        lastName: 'Doe',
      });

      await authenticateAs(this.user);
    });

    test('shows existing comments and can add a new comment', async function (assert) {
      this.server.get('/api/flights/87296/json', MockFlight.JSON);
      this.server.get('/api/flights/87296', MockFlight.EXTENDED);

      this.server.post('/api/flights/87296/comments', function (schema, request) {
        let payload = JSON.parse(request.requestBody);
        assert.step(`add-comment(${payload.text})`);
        return { id: 2 };
      });

      await visit('/flights/87296');
      await click('[data-test-sidebar-tab="comments"]');
      assert.dom('[data-test-comment]').exists({ count: 1 });
      assert.dom('[data-test-comment]').hasText('Jane Doe:\xa0 8-o');
      assert.dom('[data-test-add-comment]').exists();

      await fillIn('[data-test-add-comment] [data-test-input]', 'This is a great flight! 🎉');
      await click('[data-test-add-comment] [data-test-submit]');
      assert.dom('[data-test-comment]').exists({ count: 2 });
      assert.dom('[data-test-comment="0"]').hasText('Jane Doe:\xa0 8-o');
      assert.dom('[data-test-comment="1"]').hasText('John Doe:\xa0 This is a great flight! 🎉');

      assert.dom('[data-test-add-comment] [data-test-input]').hasValue('');

      assert.verifySteps(['add-comment(This is a great flight! 🎉)']);
    });

    test('error case', async function (assert) {
      this.server.get('/api/flights/87296/json', MockFlight.JSON);
      this.server.get('/api/flights/87296', MockFlight.EXTENDED);

      this.server.post('/api/flights/87296/comments', {}, 500);

      await visit('/flights/87296');
      await click('[data-test-sidebar-tab="comments"]');
      assert.dom('[data-test-comment]').exists({ count: 1 });
      assert.dom('[data-test-comment]').hasText('Jane Doe:\xa0 8-o');
      assert.dom('[data-test-add-comment]').exists();

      await fillIn('[data-test-add-comment] [data-test-input]', 'This is a great flight! 🎉');
      await click('[data-test-add-comment] [data-test-submit]');
      assert
        .dom('[data-test-notification-message]')
        .hasText('An error occured while adding your comment. Please try again later.');

      assert.dom('[data-test-comment]').exists({ count: 1 });
      assert.dom('[data-test-comment]').hasText('Jane Doe:\xa0 8-o');

      assert.dom('[data-test-add-comment] [data-test-input]').hasValue('This is a great flight! 🎉');
    });

    test('loading state', async function (assert) {
      this.server.get('/api/flights/87296/json', MockFlight.JSON);
      this.server.get('/api/flights/87296', MockFlight.EXTENDED);

      let deferred = defer();
      this.server.post('/api/flights/87296/comments', () => deferred.promise, 500);

      await visit('/flights/87296');
      await click('[data-test-sidebar-tab="comments"]');
      await fillIn('[data-test-add-comment] [data-test-input]', 'This is a great flight! 🎉');
      assert.dom('[data-test-spinner]').doesNotExist();

      click('[data-test-add-comment] [data-test-submit]');
      await waitFor('[data-test-spinner]');
      assert.dom('[data-test-spinner]').exists();

      deferred.resolve({ id: 2 });
      await settled();
      assert.dom('[data-test-spinner]').doesNotExist();
    });

    test('can delete own comment', async function (assert) {
      this.server.get('/api/flights/87296/json', MockFlight.JSON);
      this.server.get('/api/flights/87296', {
        ...MockFlight.EXTENDED,
        comments: [
          {
            id: 5,
            user: { id: Number(this.user.id), name: 'John Doe' },
            text: 'My own comment',
          },
          {
            id: 6,
            user: { id: 649, name: 'Jane Doe' },
            text: 'Not my comment',
          },
        ],
      });

      this.server.delete('/api/flights/87296/comments/5', function () {
        assert.step('delete-comment(5)');
        return {};
      });

      await visit('/flights/87296');
      await click('[data-test-sidebar-tab="comments"]');
      assert.dom('[data-test-comment]').exists({ count: 2 });

      // only the own comment has a delete button
      assert.dom('[data-test-comment="0"] [data-test-delete-comment]').exists();
      assert.dom('[data-test-comment="1"] [data-test-delete-comment]').doesNotExist();

      await click('[data-test-comment="0"] [data-test-delete-comment]');
      assert.dom('[data-test-comment]').exists({ count: 1 });
      assert.dom('[data-test-comment="0"]').hasText('Jane Doe:\xa0 Not my comment');

      assert.verifySteps(['delete-comment(5)']);
    });
  });
});
