// SPDX-License-Identifier: MIT
// Lab helper: ask WirePlumber 0.5's own code what a v4l2 rule file does.
//
//   match_rules names RULEFILE < cases.tsv
//     One device per input line: "product name<TAB>capabilities<TAB>bus path".
//     Applies RULEFILE's monitor.v4l2.rules with
//     wp_json_utils_match_rules_update_properties(), the C function behind
//     create-device.lua's JsonUtils.match_rules_update_properties(), and prints
//     "disabled|kept<TAB>updated-props<TAB>product name" per line.
//   match_rules sections SECTION...
//     Opens wireplumber.conf the way the daemon does (its search path plus every
//     wireplumber.conf.d fragment) and prints "SECTION<TAB>sha256<TAB>bytes" of
//     each merged section, "SECTION<TAB>null<TAB>0" when no file defines it.
//     Only hashes are printed: no configuration text leaves this program.
// No PipeWire connection and no device access; run inside the lab sandbox.
#include <wp/wp.h>
#include <stdio.h>
#include <string.h>

static int names(const char *file)
{
	g_autofree gchar *text = NULL, *wrapped = NULL;
	g_autoptr(GError) err = NULL;
	g_autoptr(WpSpaJson) conf = NULL, rules = NULL;
	char line[2048];

	if (!g_file_get_contents(file, &text, NULL, &err)) {
		fprintf(stderr, "%s\n", err->message);
		return 2;
	}
	/* A .conf fragment is the body of an object; the daemon parses it the same way. */
	wrapped = g_strdup_printf("{\n%s\n}", text);
	conf = wp_spa_json_new_from_string(wrapped);
	if (!conf || !wp_spa_json_is_object(conf) ||
	    !wp_spa_json_object_get(conf, "monitor.v4l2.rules", "J", &rules, NULL)) {
		fprintf(stderr, "%s: no monitor.v4l2.rules section\n", file);
		return 2;
	}
	while (fgets(line, sizeof(line), stdin)) {
		g_auto(GStrv) f = NULL;
		g_autoptr(WpProperties) props = NULL;
		const gchar *d;
		gint n;

		line[strcspn(line, "\n")] = '\0';
		if (!line[0])
			continue;
		f = g_strsplit(line, "\t", 3);
		props = wp_properties_new("device.api", "v4l2", "media.class", "Video/Device", NULL);
		wp_properties_set(props, "device.product.name", f[0]);
		if (f[1] && f[1][0])
			wp_properties_set(props, "device.capabilities", f[1]);
		if (f[1] && f[2] && f[2][0])
			wp_properties_set(props, "device.bus-path", f[2]);
		n = wp_json_utils_match_rules_update_properties(rules, props);
		d = wp_properties_get(props, "device.disabled");
		printf("%s\t%d\t%s\n", (d && strcmp(d, "true") == 0) ? "disabled" : "kept", n, f[0]);
	}
	return 0;
}

static int sections(int n, char **sec)
{
	g_autoptr(GError) err = NULL;
	g_autoptr(WpConf) conf = wp_conf_new_open("wireplumber.conf", NULL, &err);

	if (!conf) {
		fprintf(stderr, "wireplumber.conf: %s\n", err ? err->message : "not found");
		return 2;
	}
	for (int i = 0; i < n; i++) {
		g_autoptr(WpSpaJson) s = wp_conf_get_section(conf, sec[i]);
		g_autofree gchar *str = s ? wp_spa_json_to_string(s) : NULL;
		g_autofree gchar *sum = str ? g_compute_checksum_for_string(G_CHECKSUM_SHA256, str, -1) : NULL;

		printf("%s\t%s\t%zu\n", sec[i], sum ? sum : "null", str ? strlen(str) : (size_t)0);
	}
	return 0;
}

int main(int argc, char **argv)
{
	wp_init(WP_INIT_ALL);
	if (argc == 3 && strcmp(argv[1], "names") == 0)
		return names(argv[2]);
	if (argc >= 3 && strcmp(argv[1], "sections") == 0)
		return sections(argc - 2, argv + 2);
	fprintf(stderr, "usage: match_rules names RULEFILE < cases.tsv | match_rules sections SECTION...\n");
	return 2;
}
