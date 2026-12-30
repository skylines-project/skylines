import { click, currentURL, fillIn, visit, waitUntil } from '@ember/test-helpers';
import { module, test } from 'qunit';

import { t } from 'ember-intl/test-support';
import { selectChoose } from 'ember-power-select/test-support';

import { setupApplicationTest } from '../test-helpers';
import { authenticateAs } from '../test-helpers/auth';

async function setupClub(server, role) {
  let club = server.create('club');
  let owner = server.create('user', {
    firstName: 'Olivia',
    lastName: 'Owner',
    email: 'owner@example.com',
    club,
  });
  let member = server.create('user', {
    firstName: 'Max',
    lastName: 'Member',
    email: 'member@example.com',
    club,
  });

  let actor = owner;
  if (role !== 'owner') {
    actor = server.create('user', {
      firstName: 'Alex',
      lastName: role,
      email: `${role}@example.com`,
      admin: role === 'admin',
      club: role === 'unrelated' ? null : club,
    });
  }
  club.update({ owner });
  let other = server.create('club', { name: 'Other Club' });

  await authenticateAs(actor);
  return { club, actor, owner, member, other };
}

async function clickWhenEnabled(selector) {
  await waitUntil(
    () => {
      let button = document.querySelector(selector);
      return button && !button.disabled;
    },
    { timeout: 3000 },
  );
  await click(selector);
}

module('Acceptance | club management', function (hooks) {
  setupApplicationTest(hooks);

  ['owner', 'admin'].forEach(role => {
    test(`${role} can hand over the club to a current member`, async function (assert) {
      let { club, owner, member } = await setupClub(this.server, role);
      let outsider = this.server.create('user', {
        firstName: 'Outsider',
        lastName: 'User',
        email: 'outsider@example.com',
      });

      await visit(`/clubs/${club.id}/edit`);
      assert.dom('[data-test-club-owner] .ember-power-select-selected-item').hasText(owner.name);

      await click('[data-test-club-owner] .ember-power-select-trigger');
      assert.dom('.ember-basic-dropdown-content').includesText(owner.name);
      assert.dom('.ember-basic-dropdown-content').includesText(member.name);
      assert.dom('.ember-basic-dropdown-content').doesNotIncludeText(outsider.name);

      await selectChoose('[data-test-club-owner]', member.name);
      await clickWhenEnabled('[data-test-save-club]');

      assert.equal(currentURL(), `/clubs/${club.id}`);
      assert.equal(String(club.owner.id), String(member.id));
      if (role === 'owner') {
        assert.dom('[data-test-edit-club]').doesNotExist();
      } else {
        assert.dom('[data-test-edit-club]').exists();
      }
    });
  });

  test('admin can replace a stored owner who is no longer a member', async function (assert) {
    let { club, owner, member } = await setupClub(this.server, 'admin');
    owner.update({ club: null });

    await visit(`/clubs/${club.id}/edit`);
    assert.dom('[data-test-club-owner] .ember-power-select-selected-item').doesNotExist();

    await click('[data-test-club-owner] .ember-power-select-trigger');
    assert.dom('.ember-basic-dropdown-content').doesNotIncludeText(owner.name);
    assert.dom('.ember-basic-dropdown-content').includesText(member.name);

    await selectChoose('[data-test-club-owner]', member.name);
    await clickWhenEnabled('[data-test-save-club]');

    assert.equal(currentURL(), `/clubs/${club.id}`);
    assert.equal(String(club.owner.id), String(member.id));
  });

  ['owner', 'admin'].forEach(role => {
    test(`${role} can disband the club after confirmation`, async function (assert) {
      let { club, actor, owner, member } = await setupClub(this.server, role);
      let clubId = club.id;

      await visit(`/clubs/${club.id}/edit`);
      await click('[data-test-disband-club-button]');
      assert.dom('.modal-body').includesText(t('disband-club-confirmation-text'));
      await click('[data-test-disband-club-confirm]');

      assert.equal(currentURL(), '/clubs');
      assert.notOk(this.server.schema.clubs.find(clubId));
      assert.notOk(owner.reload().club);
      assert.notOk(member.reload().club);
      assert.notOk(actor.reload().club);
    });
  });

  ['member', 'unrelated'].forEach(role => {
    test(`${role} does not see the disband action`, async function (assert) {
      let { club } = await setupClub(this.server, role);

      await visit(`/clubs/${club.id}/edit`);

      assert.dom('[data-test-disband-club-button]').doesNotExist();
      assert.ok(this.server.schema.clubs.find(club.id));
    });
  });

  ['owner', 'admin'].forEach(role => {
    test(`${role} can remove a member except the owner`, async function (assert) {
      let { club, owner, member } = await setupClub(this.server, role);

      await visit(`/clubs/${club.id}/pilots`);
      assert.dom(`[data-test-remove-member="${owner.id}"]`).doesNotExist();
      assert.dom(`[data-test-remove-member="${member.id}"]`).exists();

      await click(`[data-test-remove-member="${member.id}"]`);
      assert.dom('.modal-body').includesText(t('remove-member-confirmation-text'));
      await click('[data-test-remove-member-confirm]');

      assert.notOk(member.reload().club);
      assert.equal(String(owner.reload().club.id), String(club.id));
      assert.dom('table').doesNotIncludeText(member.name);
    });
  });

  ['member', 'unrelated'].forEach(role => {
    test(`${role} does not see member removal actions`, async function (assert) {
      let { club } = await setupClub(this.server, role);

      await visit(`/clubs/${club.id}/pilots`);

      assert.dom('[data-test-remove-member]').doesNotExist();
    });
  });

  test('owner is asked to hand over before switching clubs', async function (assert) {
    let { club, actor, other } = await setupClub(this.server, 'owner');

    await visit('/settings/club');
    await selectChoose('[data-test-choose-club]', other.name);
    await clickWhenEnabled('[data-test-choose-club-submit]');

    assert.dom('[data-test-choose-club-error]').hasText(t('owner-must-transfer'));
    assert.equal(String(actor.reload().club.id), String(club.id));
  });

  test('owner is asked to hand over before registering another club', async function (assert) {
    let { club, actor } = await setupClub(this.server, 'owner');

    await visit('/settings/club');
    await fillIn('[data-test-input="register-club-name"]', 'New Club');
    await clickWhenEnabled('[data-test-register-club-submit]');

    assert.dom('[data-test-register-club-error]').hasText(t('owner-must-transfer'));
    assert.notOk(this.server.schema.clubs.findBy({ name: 'New Club' }));
    assert.equal(String(actor.reload().club.id), String(club.id));
  });
});
