import { getOwner } from '@ember/application';
import Component from '@ember/component';
import { oneWay } from '@ember/object/computed';
import { inject as service } from '@ember/service';

import { task } from 'ember-concurrency';
import { validator, buildValidations } from 'ember-cp-validations';

const Validations = buildValidations({
  name: {
    descriptionKey: 'name',
    validators: [
      validator('presence', {
        presence: true,
        ignoreBlank: true,
      }),
      validator('unique-club-name', {
        messageKey: 'club-exists-already',
        idKey: 'club.id',
      }),
    ],
    debounce: 500,
  },
  website: {
    descriptionKey: 'website',
    validators: [validator('format', { allowBlank: true, type: 'url' })],
    debounce: 500,
  },
});

export default Component.extend(Validations, {
  tagName: '',

  ajax: service(),
  account: service(),

  error: null,
  members: null,
  owner: null,
  showDisbandModal: false,

  name: oneWay('club.name'),
  website: oneWay('club.website'),

  init() {
    this._super(...arguments);
    this.set('router', getOwner(this).lookup('router:main'));
    this.resetOwner();
  },

  didReceiveAttrs() {
    this._super(...arguments);
    this.resetOwner();
  },

  resetOwner() {
    let ownerId = this.get('club.owner.id');
    let members = this.get('members') || [];
    let owner = members.find(member => String(member.id) === String(ownerId));
    this.set('owner', owner || null);
  },

  actions: {
    async submit() {
      let { validations } = await this.validate();
      if (validations.get('isValid')) {
        this.saveTask.perform();
      }
    },

    setOwner(owner) {
      this.set('owner', owner);
    },
  },

  saveTask: task(function* () {
    let id = this.get('club.id');
    let json = this.getProperties('name', 'website');
    let owner = this.get('owner');
    if (owner) {
      json.ownerId = owner.id;
    }

    try {
      yield this.ajax.request(`/api/clubs/${id}`, { method: 'POST', json });
      let club = yield this.ajax.request(`/api/clubs/${id}`);
      this.set('club.name', club.name);
      this.set('club.website', club.website);
      this.set('club.owner', club.owner);
      this.set('club.isWritable', club.isWritable);
      this.router.transitionTo('club', id);
    } catch (error) {
      this.set('error', error);
    }
  }).drop(),

  disbandTask: task(function* () {
    let id = this.get('club.id');
    let clubId = this.get('account.club.id');

    try {
      yield this.ajax.request(`/api/clubs/${id}`, { method: 'DELETE' });
      this.set('showDisbandModal', false);
      if (String(clubId) === String(id)) {
        yield this.account.loadSettings();
      }
      this.router.transitionTo('clubs');
    } catch (error) {
      this.set('error', error);
    }
  }).drop(),
});
