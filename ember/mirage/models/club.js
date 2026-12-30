import { Model, belongsTo } from 'ember-cli-mirage';

export default Model.extend({
  owner: belongsTo('user', { inverse: null }),
  isWritable: false,
});
