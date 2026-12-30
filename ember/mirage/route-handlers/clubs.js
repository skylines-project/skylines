import { Response } from 'ember-cli-mirage';

import { getSession } from '../utils/session';

function clubJSON(club) {
  return {
    id: Number(club.id),
    name: club.name,
    website: club.website,
    timeCreated: club.timeCreated,
    isWritable: Boolean(club.isWritable),
    owner: club.owner
      ? {
          id: Number(club.owner.id),
          name: club.owner.name,
        }
      : null,
  };
}

export function register(server) {
  server.get('/api/clubs', function (schema, request) {
    let clubs = schema.clubs.all().models;
    if (request.queryParams.name) {
      clubs = clubs.filter(club => club.name === request.queryParams.name);
    }
    return {
      clubs: clubs.map(club => ({
        id: Number(club.id),
        name: club.name,
      })),
    };
  });

  server.get('/api/clubs/:id', function (schema, request) {
    let club = schema.clubs.find(request.params.id);
    if (!club) {
      return new Response(404, {}, {});
    }
    return clubJSON(club);
  });

  server.post('/api/clubs/:id', function (schema, request) {
    let { user } = getSession(schema);
    let club = schema.clubs.find(request.params.id);
    if (!user) {
      return new Response(401, {}, { error: 'invalid-token' });
    }
    if (!club.isWritable) {
      return new Response(403, {}, { error: 'forbidden' });
    }

    let data = JSON.parse(request.requestBody);
    if ('ownerId' in data) {
      let owner = schema.users.find(data.ownerId);
      if (!owner || !owner.club || owner.club.id !== club.id) {
        return new Response(422, {}, { error: 'owner-must-be-member' });
      }
      club.update({ owner });
    }
    if ('name' in data) {
      club.update({ name: data.name });
    }
    if ('website' in data) {
      club.update({ website: data.website });
    }
    return {};
  });

  server.delete('/api/clubs/:id', function (schema, request) {
    let { user } = getSession(schema);
    let club = schema.clubs.find(request.params.id);
    if (!user) {
      return new Response(401, {}, { error: 'invalid-token' });
    }
    if (!club.isWritable) {
      return new Response(403, {}, { error: 'forbidden' });
    }

    schema.users
      .all()
      .models.filter(member => member.club && member.club.id === club.id)
      .forEach(member => member.update({ club: null }));
    club.destroy();
    return {};
  });

  server.delete('/api/clubs/:id/members/:user_id', function (schema, request) {
    let { user } = getSession(schema);
    let club = schema.clubs.find(request.params.id);
    let member = schema.users.find(request.params.user_id);
    if (!user) {
      return new Response(401, {}, { error: 'invalid-token' });
    }
    if (!club.isWritable) {
      return new Response(403, {}, { error: 'forbidden' });
    }
    if (!member || !member.club || member.club.id !== club.id) {
      return new Response(404, {}, {});
    }
    if (club.owner && club.owner.id === member.id) {
      return new Response(422, {}, { error: 'owner-must-transfer' });
    }
    member.update({ club: null });
    return {};
  });
}
