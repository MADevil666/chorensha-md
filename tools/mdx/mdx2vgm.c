/*
	mdx2vgm : convertit un fichier MDX (X68000, pilote MXDRV) en
	  - <sortie>.vgm : journal des écritures dans le YM2151 (OPM, 4 MHz), avec point de boucle
	  - <sortie>.wav : rendu audio de référence (2 tours de boucle + fondu)

	S'appuie sur portable_mdx (Yosshin) : le séquenceur MXDRV d'origine est émulé tel quel,
	on enregistre simplement chaque écriture OPM qu'il fait (MXDRV_SetOpmWriteCallback).

	Usage : mdx2vgm <entree.mdx> <sortie_sans_extension>
*/
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>

#include <mdx_util.h>
#include <mxdrv.h>
#include <mxdrv_context.h>

#define RATE        44100          /* fréquence d'échantillonnage VGM */
#define CHUNK       16             /* granularité de l'horodatage : 16 échantillons = 0,36 ms */
#define OPM_CLOCK   4000000        /* YM2151 du X68000 */

/* ---------- journal des écritures OPM ---------- */
typedef struct { uint32_t sample; uint8_t reg, data; } OpmWrite;
static OpmWrite *g_log = NULL;
static size_t g_logCount = 0, g_logCap = 0;
static uint32_t g_now = 0;          /* position courante (échantillons) */
static bool g_record = true;

static void onOpmWrite(MxdrvContext *ctx, uint8_t reg, uint8_t data) {
	(void)ctx;
	if (!g_record) return;
	if (g_logCount == g_logCap) {
		g_logCap = g_logCap ? g_logCap * 2 : 65536;
		g_log = (OpmWrite *)realloc(g_log, g_logCap * sizeof(OpmWrite));
		if (!g_log) { fprintf(stderr, "memoire insuffisante\n"); exit(1); }
	}
	g_log[g_logCount].sample = g_now;
	g_log[g_logCount].reg = reg;
	g_log[g_logCount].data = data;
	g_logCount++;
}

/* ---------- utilitaires fichiers ---------- */
static void *readFile(const char *path, uint32_t *size) {
	FILE *f = fopen(path, "rb");
	if (!f) return NULL;
	fseek(f, 0, SEEK_END); long n = ftell(f); fseek(f, 0, SEEK_SET);
	void *b = malloc(n);
	if (b && fread(b, 1, n, f) != (size_t)n) { free(b); b = NULL; }
	fclose(f);
	*size = (uint32_t)n;
	return b;
}

static void put32(uint8_t *p, uint32_t v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }

typedef struct { uint8_t *p; size_t n, cap; } Buf;
static void bput(Buf *b, const void *src, size_t n) {
	if (b->n + n > b->cap) {
		b->cap = (b->n + n) * 2 + 4096;
		b->p = (uint8_t *)realloc(b->p, b->cap);
	}
	memcpy(b->p + b->n, src, n); b->n += n;
}
static void bput8(Buf *b, uint8_t v) { bput(b, &v, 1); }

static void bwait(Buf *b, uint32_t n) {
	while (n > 0) {
		if (n <= 16) { bput8(b, (uint8_t)(0x70 + n - 1)); n = 0; }
		else if (n == 735) { bput8(b, 0x62); n = 0; }
		else if (n == 882) { bput8(b, 0x63); n = 0; }
		else { uint32_t w = n > 65535 ? 65535 : n; uint8_t c[3] = { 0x61, (uint8_t)w, (uint8_t)(w >> 8) }; bput(b, c, 3); n -= w; }
	}
}

/* chaîne Shift-JIS -> UTF-16LE terminée par 0, ajoutée au tampon GD3 */
static void gd3str(Buf *b, const char *sjis) {
	wchar_t w[512] = { 0 };
	MultiByteToWideChar(932, 0, sjis, -1, w, 511);
	bput(b, w, (wcslen(w) + 1) * 2);
}

static bool writeVgm(const char *path, const char *title, uint32_t total, int64_t loopSample) {
	Buf data = { 0 };
	uint32_t t = 0;
	size_t loopOfs = 0; bool loopSet = false;
	for (size_t i = 0; i < g_logCount; i++) {
		const OpmWrite *w = &g_log[i];
		if (w->sample > total) break;
		if (loopSample >= 0 && !loopSet && w->sample >= (uint32_t)loopSample) {
			bwait(&data, (uint32_t)loopSample - t); t = (uint32_t)loopSample;
			loopOfs = data.n; loopSet = true;
		}
		if (w->sample > t) { bwait(&data, w->sample - t); t = w->sample; }
		uint8_t c[3] = { 0x54, w->reg, w->data };
		bput(&data, c, 3);
	}
	if (loopSample >= 0 && !loopSet) { bwait(&data, (uint32_t)loopSample - t); t = (uint32_t)loopSample; loopOfs = data.n; loopSet = true; }
	if (total > t) bwait(&data, total - t);
	bput8(&data, 0x66);

	Buf gd3 = { 0 };
	gd3str(&gd3, title);                      /* titre (anglais) */
	gd3str(&gd3, "");                         /* titre (japonais) */
	gd3str(&gd3, "Cho Ren Sha 68k");          /* jeu */
	gd3str(&gd3, "");
	gd3str(&gd3, "Sharp X68000");             /* système */
	gd3str(&gd3, "");
	gd3str(&gd3, "Loser Kashiwagi");          /* auteur */
	gd3str(&gd3, "");
	gd3str(&gd3, "1995-1998");                /* date */
	gd3str(&gd3, "mdx2vgm (portable_mdx)");   /* auteur du VGM */
	gd3str(&gd3, "");                         /* notes */

	uint8_t hdr[0x80] = { 0 };
	memcpy(hdr, "Vgm ", 4);
	put32(hdr + 0x08, 0x151);                                  /* version 1.51 */
	put32(hdr + 0x18, total);                                  /* nb total d'échantillons */
	if (loopSet) {
		put32(hdr + 0x1C, (uint32_t)(0x80 + loopOfs - 0x1C)); /* décalage de boucle */
		put32(hdr + 0x20, total - (uint32_t)loopSample);        /* longueur de boucle */
	}
	put32(hdr + 0x24, 60);
	put32(hdr + 0x30, OPM_CLOCK);                              /* horloge YM2151 */
	put32(hdr + 0x34, 0x80 - 0x34);                            /* début des données */
	uint32_t gd3Pos = (uint32_t)(0x80 + data.n);
	put32(hdr + 0x14, gd3Pos - 0x14);
	put32(hdr + 0x04, (uint32_t)(gd3Pos + 12 + gd3.n - 4));

	FILE *f = fopen(path, "wb");
	if (!f) return false;
	fwrite(hdr, 1, sizeof hdr, f);
	fwrite(data.p, 1, data.n, f);
	uint8_t gh[12] = { 'G', 'd', '3', ' ' };
	put32(gh + 4, 0x100);
	put32(gh + 8, (uint32_t)gd3.n);
	fwrite(gh, 1, 12, f);
	fwrite(gd3.p, 1, gd3.n, f);
	fclose(f);
	free(data.p); free(gd3.p);
	return true;
}

static bool writeWav(const char *path, const int16_t *pcm, uint32_t frames) {
	FILE *f = fopen(path, "wb");
	if (!f) return false;
	uint32_t bytes = frames * 4;
	uint8_t h[44] = { 'R','I','F','F' };
	put32(h + 4, 36 + bytes);
	memcpy(h + 8, "WAVEfmt ", 8);
	put32(h + 16, 16);
	h[20] = 1; h[22] = 2;                 /* PCM, stéréo */
	put32(h + 24, RATE); put32(h + 28, RATE * 4);
	h[32] = 4; h[34] = 16;
	memcpy(h + 36, "data", 4); put32(h + 40, bytes);
	fwrite(h, 1, 44, f);
	fwrite(pcm, 1, bytes, f);
	fclose(f);
	return true;
}

int main(int argc, char **argv) {
	if (argc < 3) {
		printf("usage : %s <entree.mdx> <sortie_sans_extension>\n", argv[0]);
		return 1;
	}
	uint32_t mdxSize = 0;
	void *mdxImage = readFile(argv[1], &mdxSize);
	if (!mdxImage) { printf("lecture impossible : %s\n", argv[1]); return 1; }

	char title[256] = "";
	MdxGetTitle(mdxImage, mdxSize, title, sizeof title);
	bool hasPdx = false;
	MdxHasPdxFileName(mdxImage, mdxSize, &hasPdx);
	if (hasPdx) printf("attention : ce MDX demande un PDX (ADPCM), ignoré\n");

	uint32_t mdxBufSize = 0, pdxBufSize = 0;
	if (!MdxGetRequiredBufferSize(mdxImage, mdxSize, 0, &mdxBufSize, &pdxBufSize)) { printf("MDX invalide\n"); return 1; }
	void *mdxBuf = malloc(mdxBufSize);
	if (!MdxUtilCreateMdxPdxBuffer(mdxImage, mdxSize, NULL, 0, mdxBuf, mdxBufSize, NULL, 0)) { printf("MDX invalide\n"); return 1; }

	MxdrvContext ctx;
	if (!MxdrvContext_Initialize(&ctx, 8 * 1024 * 1024)) return 1;
	if (MXDRV_Start(&ctx, RATE, 0, 0, 0, 1024 * 1024, 2 * 1024 * 1024, 0) != 0) return 1;
	MXDRV_PCM8Enable(&ctx, 1);
	MXDRV_TotalVolume(&ctx, 256);
	if (MXDRV_SetData2(&ctx, mdxBuf, mdxBufSize, NULL, 0) != 0) return 1;

	/* durée d'un tour (intro + boucle) et de deux tours -> longueur de la boucle */
	uint32_t t1 = MXDRV_MeasurePlayTime2(&ctx, 1, 0);
	uint32_t t2 = MXDRV_MeasurePlayTime2(&ctx, 2, 0);
	bool loops = t2 > t1 + 50;
	uint32_t loopMs = loops ? t2 - t1 : 0;
	uint32_t introMs = loops ? t1 - loopMs : t1;
	uint32_t onePass = (uint32_t)((uint64_t)t1 * RATE / 1000);
	uint32_t loopStart = (uint32_t)((uint64_t)introMs * RATE / 1000);
	uint32_t fade = loops ? 5 * RATE : 0;
	uint32_t wavFrames = (uint32_t)((uint64_t)(loops ? t2 : t1) * RATE / 1000) + fade + RATE / 2;

	MXDRV_SetOpmWriteCallback(&ctx, onOpmWrite);
	MXDRV_Play2(&ctx);

	int16_t *pcm = (int16_t *)calloc((size_t)wavFrames + CHUNK, 4);
	for (g_now = 0; g_now < wavFrames; g_now += CHUNK) {
		g_record = g_now <= onePass;
		MXDRV_GetPCM(&ctx, pcm + (size_t)g_now * 2, CHUNK);
	}
	/* fondu de sortie sur la fin du WAV */
	if (fade) {
		uint32_t start = wavFrames - fade - RATE / 2;
		for (uint32_t i = start; i < wavFrames; i++) {
			int32_t k = i < start + fade ? (int32_t)(start + fade - i) : 0;
			pcm[i * 2] = (int16_t)(pcm[i * 2] * k / (int32_t)fade);
			pcm[i * 2 + 1] = (int16_t)(pcm[i * 2 + 1] * k / (int32_t)fade);
		}
	}

	char path[MAX_PATH];
	snprintf(path, sizeof path, "%s.vgm", argv[2]);
	if (!writeVgm(path, title, onePass, loops ? (int64_t)loopStart : -1)) { printf("ecriture impossible : %s\n", path); return 1; }
	snprintf(path, sizeof path, "%s.wav", argv[2]);
	if (!writeWav(path, pcm, wavFrames)) { printf("ecriture impossible : %s\n", path); return 1; }

	/* résumé lisible par le script Python : duree;intro;boucle;ecritures;canaux_utilises */
	uint8_t used = 0;
	for (size_t i = 0; i < g_logCount; i++)
		if (g_log[i].reg == 0x08 && (g_log[i].data & 0x78)) used |= 1 << (g_log[i].data & 7);
	printf("RESUME;%u;%u;%u;%zu;%02x\n", t1, introMs, loopMs, g_logCount, used);

	MXDRV_End(&ctx);
	MxdrvContext_Terminate(&ctx);
	return 0;
}
