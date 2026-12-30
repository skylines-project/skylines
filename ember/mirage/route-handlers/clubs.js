import { Response } from 'ember-cli-mirage';

import { getSession, ownsCurrentClub } from '../utils/session';

function canManage(club, user) {
  if (!user) {
    return false;
  }
  if (user.admin) {
    return true;
  }

  return Boolean(
    club.owner && user.club && String(club.owner.id) === String(user.id) && String(club.id) === String(user.club.id),
  );
}

function clubJSON(schema, club) {
  let { user } = getSession(schema);

  return {
    id: Number(club.id),
    name: club.name,
    website: club.website,
    timeCreated: club.timeCreated,
    isWritable: canManage(club, user),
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

  server.put('/api/clubs', function (schema, request) {
    let { user } = getSession(schema);
    if (!user) {
      return new Response(401, {}, { error: 'invalid-token' });
    }

    let data = JSON.parse(request.requestBody);
    if (schema.clubs.findBy({ name: data.name })) {
      return new Response(422, {}, { error: 'duplicate-club-name' });
    }
    if (ownsCurrentClub(user)) {
      return new Response(422, {}, { error: 'owner-must-transfer' });
    }

    let club = schema.clubs.create({ name: data.name, owner: user });
    user.update({ club });
    return { id: Number(club.id) };
  });

  server.get('/api/clubs/:id', function (schema, request) {
    let club = schema.clubs.find(request.params.id);
    if (!club) {
      return new Response(404, {}, {});
    }
    return clubJSON(schema, club);
  });

  server.post('/api/clubs/:id', function (schema, request) {
    let { user } = getSession(schema);
    if (!user) {
      return new Response(401, {}, { error: 'invalid-token' });
    }

    let club = schema.clubs.find(request.params.id);
    if (!club) {
      return new Response(404, {}, {});
    }
    if (!canManage(club, user)) {
      return new Response(403, {}, { error: 'forbidden' });
    }

    let data = JSON.parse(request.requestBody);
    let owner;
    if ('ownerId' in data) {
      owner = schema.users.find(data.ownerId);
      if (!owner || !owner.club || String(owner.club.id) !== String(club.id)) {
        return new Response(422, {}, { error: 'owner-must-be-member' });
      }
    }
    if ('name' in data && data.name !== club.name && schema.clubs.findBy({ name: data.name })) {
      return new Response(422, {}, { error: 'duplicate-club-name' });
    }

    if (owner) {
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

  server.delete('/api/clubs/:id/members/:user_id', function (schema, request) {
    let { user } = getSession(schema);
    if (!user) {
      return new Response(401, {}, { error: 'invalid-token' });
    }

    let club = schema.clubs.find(request.params.id);
    if (!club) {
      return new Response(404, {}, {});
    }
    if (!canManage(club, user)) {
      return new Response(403, {}, { error: 'forbidden' });
    }

    let member = schema.users.find(request.params.user_id);
    if (!member || !member.club || String(member.club.id) !== String(club.id)) {
      return new Response(404, {}, {});
    }
    if (club.owner && String(club.owner.id) === String(member.id)) {
      return new Response(422, {}, { error: 'owner-must-transfer' });
    }

    member.update({ club: null });
    return {};
  });

  server.delete('/api/clubs/:id', function (schema, request) {
    let { user } = getSession(schema);
    if (!user) {
      return new Response(401, {}, { error: 'invalid-token' });
    }

    let club = schema.clubs.find(request.params.id);
    if (!club) {
      return new Response(404, {}, {});
    }
    if (!canManage(club, user)) {
      return new Response(403, {}, { error: 'forbidden' });
    }

    schema.users
      .all()
      .models.filter(member => member.club && String(member.club.id) === String(club.id))
      .forEach(member => member.update({ club: null }));
    club.destroy();
    return {};
  });
}
