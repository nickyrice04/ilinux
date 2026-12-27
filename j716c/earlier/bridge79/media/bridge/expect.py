"""What the J716c media and audio stack should look like on build 58 and build 79.

Sources for each row are in README.md. Names are V4L2 sysfs `name` values (vdev->name), never
/dev numbers: the 79 trial registered the scalers as video12/13 where 58 uses video15/16.
"""
from collections import Counter

BOARD = 'apple,j716c'
RELEASES = {'7.3.0-1-58-ARCH': '58', '7.3.0-1-79-ARCH': '79'}
REFERENCE = '58'

# Live on build 58 (sampled), and required on 79 for parity.
ENGINES = Counter({'apple-isp': 1, 'apple-prores': 1, 'apple-prores-decode': 1, 'apple-jpeg': 2,
                   'apple-ave': 1, 'apple-scaler': 2})
# Expected only on 79: hardware JPEG decode on T6050 (aurora-silicon/linux#6225, in 71 and later).
# The 79 trial journal shows WirePlumber disabling four JPEG V4L2 devices against two on 58.
# Inferred, not sampled: absence is reported for review, not as a regression.
NEW_ON = {'79': Counter({'apple-jpeg-dec': 2})}
# Names a bound AVD would add. AVD is unbound on both builds without avd-fw.
AVD_NODE = 'avd'
DRIVER_OF = {'apple-isp': 'apple-isp', 'apple-prores': 'apple-prores',
             'apple-prores-decode': 'apple-prores', 'apple-jpeg': 'apple-jpeg',
             'apple-jpeg-dec': 'apple-jpeg', 'apple-ave': 'apple-ave',
             'apple-scaler': 'apple-scaler', 'avd': 'avd', 'apple-ave-mctf': 'apple-ave'}
CAMERA = 'apple-isp'

# avd-drv.c maps apple,t8142-avd (the J716c fallback compatible) to this image.
AVD_COMPATIBLE = ('apple,t6050-avd', 'apple,t8142-avd')
AVD_FIRMWARE = 'apple/avd-fw-v5-t2.bin'
FIRMWARE_DIRS = ('/usr/lib/firmware/updates', '/usr/lib/firmware', '/lib/firmware')
# Signed alarm-aurora package that supplies it (evidence/avd-fw-provenance.json).
AVD_FW_PACKAGE = ('avd-fw', '0.1.aurora4-3')
AVD_FW_SHA256 = '585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f'

# Speaker protection. Any difference here is a safety stop.
UNLOCK_PARAM = '/sys/module/snd_soc_macaudio/parameters/please_blow_up_my_speakers'
SELFCHECK = '/var/lib/speakerguardd/selfcheck.bind'
SPEAKER_CARD = 'AppleJ716'
MIC_CARD = 'AppleJ716HPAI'
SELFCHECK_FIELDS = {'result': 'pass', 'board': 'j716c', 'card': 'AppleJ716', 'amps': '6',
                    'sense': '12', 'family': 'sn012776', 'key': 'j716'}
SUPERVISOR = '/usr/lib/speakerguardd-v2/speakerguardd'
# The silent switch test runs after login; before this uptime a missing record is pending.
SELFCHECK_GRACE_S = 900
# /proc/asound/pcm on build 58: card-device and direction.
PCMS = {'00-00': {'capture'}, '01-00': {'playback', 'capture'}, '01-01': {'playback'},
        '01-02': {'capture'}}

# Package floors and conflicts from the linux-aurora 79 .PKGINFO (also unchanged since 58).
PACKAGE_FLOORS = {'aurora-audio': '4.1.aurora2-12', 'speakerguardd-v2': '1.0.0alpha.2-19'}
PACKAGE_REPORT = ('aurora-audio', 'speakerguardd-v2', 'alsa-ucm-conf-aurora', 'pipewire',
                  'wireplumber', 'ffmpeg', 'mpv', 'avd-fw', 'libva-v4l2-request-avd',
                  'gst-plugins-bad-libs', 'mesa-aurora')

# Media and audio modules compared between module trees.
MODULES = {
    'apple-avd': 'kernel/drivers/media/platform/apple/avd/apple-avd.ko',
    'apple-ave': 'kernel/drivers/media/platform/apple/ave/apple-ave.ko',
    'apple-ave-dma': 'kernel/drivers/media/platform/apple/ave/apple-ave-dma.ko',
    'apple-prores': 'kernel/drivers/media/platform/apple/prores/apple-prores.ko',
    'apple-jpeg': 'kernel/drivers/media/platform/apple/jpeg/apple-jpeg.ko',
    'apple-scaler': 'kernel/drivers/media/platform/apple/scaler/apple-scaler.ko',
    'apple-isp': 'kernel/drivers/media/platform/apple/isp/apple-isp.ko',
    'v4l2-mem2mem': 'kernel/drivers/media/v4l2-core/v4l2-mem2mem.ko',
    'snd-soc-macaudio': 'kernel/sound/soc/apple/snd-soc-macaudio.ko',
    'snd-soc-apple-mca': 'kernel/sound/soc/apple/snd-soc-apple-mca.ko',
    'snd-soc-aop': 'kernel/sound/soc/apple/snd-soc-aop.ko',
    'snd-soc-t8152-aop-audio': 'kernel/sound/soc/apple/snd-soc-t8152-aop-audio.ko',
    'snd-soc-tas2764': 'kernel/sound/soc/codecs/snd-soc-tas2764.ko',
    'snd-soc-cs42l84': 'kernel/sound/soc/codecs/snd-soc-cs42l84.ko',
    'apple-admac': 'kernel/drivers/dma/apple-admac.ko',
    'aop': 'kernel/drivers/soc/apple/aop.ko',
}
# Firmware names the J716c nodes ask for; 79 must keep offering each.
J716C_FIRMWARE = {'apple-avd': [AVD_FIRMWARE], 'apple-prores': ['apple/prores-t6050-init.bin'],
                  'apple-scaler': ['apple/msr-t6050.bin']}
# Strings the speaker gate depends on. "Speaker Protection Interface" marks a dual kernel,
# which would hand the speakers back to the kernel volume lock unless the upgrade switched them.
MACAUDIO_STRINGS = (b'Speaker Protection', b'Speaker Protection Interface', b'Speaker Volume Unlock',
                    b'please_blow_up_my_speakers')

# Media and audio nodes compared between device trees, by exact first compatible.
DT_COMPATIBLES = ('apple,t6050-avd', 'apple,t6050-prores', 'apple,t6050-jpeg', 'apple,t6050-ave',
                  'apple,t6050-scaler', 'apple,t6050-isp', 'apple,j716-macaudio', 'apple,t6050-admac',
                  'apple,t6050-aop-audio', 'apple,t6050-sio', 'apple,t6050-display-admac',
                  'apple,t6050-pmc', 'ti,sn012776', 'cirrus,cs42l84')
# Speaker amp and codec nodes: every property must match between builds, except phandles.
DT_SAFETY = ('ti,sn012776', 'cirrus,cs42l84', 'apple,j716-macaudio')
# The DTBs each build boots. 58: aurora/v10 measured in plan c82817b6f0e1 (base.measurements.esp-dtb);
# eye58d carries the byte-identical file. 79: the signed eye79 bundle manifest.
DTB58 = ('kernel/bundles/eye58d/efi/aurora/eye58d/t6050-j716c-j716s.dtb',
         'e885adebf1f90e582e59ad07ec315e3e3cc618ad35d675d7fb607601ebd0f8c0')
DTB79 = ('kernel/bundles/eye79/efi/aurora/eye79/t6050-j716c-j716s.dtb',
         '2a3fdabbe9847d89e1018a1067778240a20bf8d5f4bd8a1190c170974e0d45d6')
