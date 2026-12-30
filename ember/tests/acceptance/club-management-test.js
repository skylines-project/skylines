import { click, currentURL, fillIn, visit } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { t } from 'ember-intl/test-support';
import { selectChoose } from 'ember-power-select/test-support';

import { setupApplicationTest } from '../test-helpers';
import { authenticateAs } from '../test-helpers/auth';

module('Acceptance | club management', function (hooks) {
  setupApplicationTest(hooks);

  test('owner dropdown lists current members and saves the picked owner', async function (assert) {
    let club = this.server.create('club', { isWritable: true });
    let owner = this.server.create('user', {
      firstName: 'Jane',
      lastName: 'Doe',
      email: 'jane@example.com',
      club,
    });
    let member = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
      email: 'john@example.com',
      club,
    });
    club.update({ owner });

    await authenticateAs(owner);
    await visit(`/clubs/${club.id}/edit`);

    assert.dom('[data-test-club-owner] .ember-power-select-selected-item').hasText('Jane Doe');

    await selectChoose('[data-test-club-owner]', 'John Doe');
    this.server.post('/api/clubs/:id', function (schema, request) {
      let data = JSON.parse(request.requestBody);
      assert.equal(data.ownerId, Number(member.id));
      assert.step('saved-owner');
      schema.clubs.find(request.params.id).update({ owner: member, isWritable: false });
      return {};
    });

    await click('button[type="submit"]');
    assert.verifySteps(['saved-owner']);
    assert.equal(currentURL(), `/clubs/${club.id}`);
    assert.dom('.btn-default').doesNotIncludeText(t('edit'));
  });

  test('admin sees an empty owner dropdown when the club has no stored owner', async function (assert) {
    let club = this.server.create('club', { isWritable: true, owner: null });
    this.server.create('user', { firstName: 'John', lastName: 'Doe', email: 'john@example.com', club });
    let admin = this.server.create('user', {
      firstName: 'Ann',
      lastName: 'Admin',
      email: 'ann@example.com',
      admin: true,
    });

    await authenticateAs(admin);
    await visit(`/clubs/${club.id}/edit`);

    assert.dom('[data-test-club-owner] .ember-power-select-selected-item').doesNotExist();

    this.server.post('/api/clubs/:id', function (schema, request) {
      let data = JSON.parse(request.requestBody);
      assert.equal(data.name, 'New name');
      assert.notOk('ownerId' in data);
      assert.step('saved-without-owner');
      schema.clubs.find(request.params.id).update({ name: data.name });
      return {};
    });
    await fillIn('[data-test-input="club-name"]', 'New name');
    await click('button[type="submit"]');
    assert.verifySteps(['saved-without-owner']);
    assert.equal(currentURL(), `/clubs/${club.id}`);
    assert.dom('h1').hasText('New name');
  });

  test('admin sees an empty owner dropdown when the stored owner left', async function (assert) {
    let club = this.server.create('club', { isWritable: true });
    let formerOwner = this.server.create('user', {
      firstName: 'Jane',
      lastName: 'Doe',
      email: 'jane@example.com',
    });
    let member = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
      email: 'john@example.com',
      club,
    });
    club.update({ owner: formerOwner });
    let admin = this.server.create('user', {
      firstName: 'Ann',
      lastName: 'Admin',
      email: 'ann@example.com',
      admin: true,
    });

    await authenticateAs(admin);
    await visit(`/clubs/${club.id}/edit`);

    assert.dom('[data-test-club-owner]').doesNotIncludeText('Jane Doe');
    assert.dom('[data-test-club-owner] .ember-power-select-selected-item').doesNotExist();

    this.server.post('/api/clubs/:id', function (schema, request) {
      let data = JSON.parse(request.requestBody);
      assert.equal(data.name, 'Kept name');
      assert.notOk('ownerId' in data);
      assert.step('saved-without-owner');
      schema.clubs.find(request.params.id).update({ name: data.name });
      return {};
    });
    await fillIn('[data-test-input="club-name"]', 'Kept name');
    await click('button[type="submit"]');
    assert.verifySteps(['saved-without-owner']);

    await visit(`/clubs/${club.id}/edit`);
    await selectChoose('[data-test-club-owner]', 'John Doe');
    this.server.post('/api/clubs/:id', function (schema, request) {
      let data = JSON.parse(request.requestBody);
      assert.equal(data.ownerId, Number(member.id));
      assert.step('replaced-owner');
      schema.clubs.find(request.params.id).update({ owner: member });
      return {};
    });
    await click('button[type="submit"]');
    assert.verifySteps(['replaced-owner']);
  });

  test('edit page loads and saves when the club has no members', async function (assert) {
    let club = this.server.create('club', { isWritable: true, owner: null, name: 'Empty Club' });
    let admin = this.server.create('user', {
      firstName: 'Ann',
      lastName: 'Admin',
      email: 'ann@example.com',
      admin: true,
    });

    await authenticateAs(admin);
    await visit(`/clubs/${club.id}/edit`);
    assert.equal(currentURL(), `/clubs/${club.id}/edit`);
    assert.dom('[data-test-club-owner] .ember-power-select-selected-item').doesNotExist();

    await fillIn('[data-test-input="club-name"]', 'Still Empty');
    await click('button[type="submit"]');
    assert.equal(currentURL(), `/clubs/${club.id}`);
    assert.dom('h1').hasText('Still Empty');
  });

  test('owner can disband a club after confirmation', async function (assert) {
    let club = this.server.create('club', { isWritable: true, name: 'AeroClub Aachen' });
    let owner = this.server.create('user', {
      firstName: 'Jane',
      lastName: 'Doe',
      email: 'jane@example.com',
      club,
    });
    club.update({ owner });

    await authenticateAs(owner);
    await visit(`/clubs/${club.id}/edit`);

    await click('[data-test-disband-club-button]');
    assert.dom('.modal-body').includesText(t('disband-club-confirmation-text'));
    await click('[data-test-disband-club-confirm]');

    assert.equal(currentURL(), '/clubs');
  });

  test('writable club members can be removed except the owner', async function (assert) {
    let club = this.server.create('club', { isWritable: true });
    let owner = this.server.create('user', {
      firstName: 'Jane',
      lastName: 'Doe',
      email: 'jane@example.com',
      club,
    });
    let member = this.server.create('user', {
      firstName: 'John',
      lastName: 'Doe',
      email: 'john@example.com',
      club,
    });
    club.update({ owner });

    await authenticateAs(owner);
    await visit(`/clubs/${club.id}/pilots`);

    assert.dom(`[data-test-remove-member="${owner.id}"]`).doesNotExist();
    assert.dom(`[data-test-remove-member="${member.id}"]`).exists();

    await click(`[data-test-remove-member="${member.id}"]`);
    assert.dom('.modal-body').includesText(t('remove-member-confirmation-text'));
    await click('[data-test-remove-member-confirm]');

    assert.dom(`[data-test-remove-member="${member.id}"]`).doesNotExist();
    assert.dom('table').doesNotIncludeText('John Doe');
  });
});
