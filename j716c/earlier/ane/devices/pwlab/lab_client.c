// SPDX-License-Identifier: MIT
/*
 * lab_client: connect to the isolated lab PipeWire, list the globals this client
 * may see, and apply libwebrtc's camera predicate to every node
 * (pipewire_session.cc OnRegistryGlobal: node.description and node.name present,
 * media.role == "Camera", object.serial present; media.class is not checked).
 * Prints one JSON object on stdout. It never opens streams or devices.
 *
 *   lab_client [--portal APP_ID ROLES] [--timeout-ms N]
 *
 * --portal emulates a client handed over by xdg-desktop-portal. It connects with
 * pipewire.client.access=portal, so module-access (legacy mode) marks it
 * pipewire.access=portal and leaves it without permissions until the session
 * manager grants them, plus the two keys xdg-desktop-portal camera.c sets:
 * pipewire.access.portal.app_id and pipewire.access.portal.media_roles.
 * (On a real desktop module-portal marks the portal's own connection instead;
 * the session manager sees the same pipewire.access value either way.)
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <spa/utils/result.h>
#include <spa/utils/string.h>
#include <pipewire/pipewire.h>

#define MAX_NODES 64

struct node {
	char name[96];
	char media_class[48];
	char media_role[32];
	int webrtc_camera;
};

struct data {
	struct pw_main_loop *loop;
	struct pw_core *core;
	struct pw_registry *registry;
	struct spa_hook core_listener;
	struct spa_hook registry_listener;
	int seq;
	int synced;
	int error;
	char error_msg[128];
	int n_nodes;
	struct node nodes[MAX_NODES];
	int n_devices, n_clients, n_other;
};

static void copy(char *dst, size_t size, const char *src)
{
	snprintf(dst, size, "%s", src ? src : "");
}

static void json_string(const char *s)
{
	putchar('"');
	for (; *s; s++) {
		unsigned char c = (unsigned char)*s;
		if (c == '"' || c == '\\')
			printf("\\%c", c);
		else if (c < 0x20)
			printf("\\u%04x", c);
		else
			putchar(c);
	}
	putchar('"');
}

static void registry_global(void *user, uint32_t id, uint32_t permissions,
		const char *type, uint32_t version, const struct spa_dict *props)
{
	struct data *d = user;

	if (spa_streq(type, PW_TYPE_INTERFACE_Node)) {
		const char *desc, *name, *role, *serial;
		struct node *n;

		if (d->n_nodes >= MAX_NODES)
			return;
		n = &d->nodes[d->n_nodes++];
		desc = props ? spa_dict_lookup(props, PW_KEY_NODE_DESCRIPTION) : NULL;
		name = props ? spa_dict_lookup(props, PW_KEY_NODE_NAME) : NULL;
		role = props ? spa_dict_lookup(props, PW_KEY_MEDIA_ROLE) : NULL;
		serial = props ? spa_dict_lookup(props, PW_KEY_OBJECT_SERIAL) : NULL;
		copy(n->name, sizeof(n->name), name);
		copy(n->media_class, sizeof(n->media_class),
				props ? spa_dict_lookup(props, PW_KEY_MEDIA_CLASS) : NULL);
		copy(n->media_role, sizeof(n->media_role), role);
		n->webrtc_camera = desc && name && role && spa_streq(role, "Camera") && serial;
	} else if (spa_streq(type, PW_TYPE_INTERFACE_Device)) {
		d->n_devices++;
	} else if (spa_streq(type, PW_TYPE_INTERFACE_Client)) {
		d->n_clients++;
	} else {
		d->n_other++;
	}
}

static const struct pw_registry_events registry_events = {
	PW_VERSION_REGISTRY_EVENTS,
	.global = registry_global,
};

static void core_done(void *user, uint32_t id, int seq)
{
	struct data *d = user;

	if (id == PW_ID_CORE && seq == d->seq) {
		d->synced = 1;
		pw_main_loop_quit(d->loop);
	}
}

static void core_error(void *user, uint32_t id, int seq, int res, const char *message)
{
	struct data *d = user;

	if (id == PW_ID_CORE) {
		d->error = res;
		copy(d->error_msg, sizeof(d->error_msg), message);
		pw_main_loop_quit(d->loop);
	}
}

static const struct pw_core_events core_events = {
	PW_VERSION_CORE_EVENTS,
	.done = core_done,
	.error = core_error,
};

static void on_timeout(void *user, uint64_t expirations)
{
	struct data *d = user;

	pw_main_loop_quit(d->loop);
}

int main(int argc, char *argv[])
{
	struct data d = { 0 };
	struct pw_context *context;
	struct pw_properties *props;
	struct spa_source *timer;
	struct timespec timeout = { 0 };
	const char *app_id = NULL, *roles = NULL;
	long timeout_ms = 5000;
	int i;

	for (i = 1; i < argc; i++) {
		if (spa_streq(argv[i], "--portal") && i + 2 < argc) {
			app_id = argv[++i];
			roles = argv[++i];
		} else if (spa_streq(argv[i], "--timeout-ms") && i + 1 < argc) {
			timeout_ms = strtol(argv[++i], NULL, 10);
		} else {
			fprintf(stderr, "usage: %s [--portal APP_ID ROLES] [--timeout-ms N]\n", argv[0]);
			return 2;
		}
	}

	pw_init(&argc, &argv);
	d.loop = pw_main_loop_new(NULL);
	context = pw_context_new(pw_main_loop_get_loop(d.loop),
			pw_properties_new(PW_KEY_CONFIG_NAME, "client.conf", NULL), 0);
	if (context == NULL) {
		printf("{\"error\":\"context\"}\n");
		return 3;
	}
	props = pw_properties_new(PW_KEY_APP_NAME, "lab-client", NULL);
	if (app_id) {
		pw_properties_set(props, PW_KEY_CLIENT_ACCESS, "portal");
		pw_properties_set(props, "pipewire.access.portal.app_id", app_id);
		pw_properties_set(props, "pipewire.access.portal.media_roles", roles);
	}
	d.core = pw_context_connect(context, props, 0);
	if (d.core == NULL) {
		printf("{\"error\":\"connect\"}\n");
		return 3;
	}
	pw_core_add_listener(d.core, &d.core_listener, &core_events, &d);
	d.registry = pw_core_get_registry(d.core, PW_VERSION_REGISTRY, 0);
	pw_registry_add_listener(d.registry, &d.registry_listener, &registry_events, &d);
	d.seq = pw_core_sync(d.core, PW_ID_CORE, 0);

	timer = pw_loop_add_timer(pw_main_loop_get_loop(d.loop), on_timeout, &d);
	timeout.tv_sec = timeout_ms / 1000;
	timeout.tv_nsec = (timeout_ms % 1000) * 1000000L;
	pw_loop_update_timer(pw_main_loop_get_loop(d.loop), timer, &timeout, NULL, false);
	pw_main_loop_run(d.loop);

	printf("{\"mode\":\"%s\",\"app_id\":", app_id ? "portal" : "native");
	json_string(app_id ? app_id : "");
	printf(",\"media_roles\":");
	json_string(roles ? roles : "");
	printf(",\"synced\":%s,\"error\":", d.synced ? "true" : "false");
	json_string(d.error ? d.error_msg : "");
	printf(",\"nodes\":[");
	int cams = 0;
	for (i = 0; i < d.n_nodes; i++) {
		struct node *n = &d.nodes[i];
		printf("%s{\"name\":", i ? "," : "");
		json_string(n->name);
		printf(",\"media_class\":");
		json_string(n->media_class);
		printf(",\"media_role\":");
		json_string(n->media_role);
		printf(",\"webrtc_camera\":%s}", n->webrtc_camera ? "true" : "false");
		cams += n->webrtc_camera;
	}
	printf("],\"webrtc_cameras\":%d,\"devices\":%d,\"clients\":%d,\"other_globals\":%d}\n",
			cams, d.n_devices, d.n_clients, d.n_other);

	pw_proxy_destroy((struct pw_proxy *)d.registry);
	pw_core_disconnect(d.core);
	pw_context_destroy(context);
	pw_main_loop_destroy(d.loop);
	pw_deinit();
	return d.synced ? 0 : 1;
}
