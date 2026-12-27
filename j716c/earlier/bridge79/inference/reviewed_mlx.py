"""The original 58 release remains available for historical evidence and rollback checks.

ACTIVE is a static audit pin. It grants no 79 permission. Use review_release.py
to prepare a proposed update from an independently verified release manifest.
"""
BASELINE = {
    'name': 'q4-jdfuw822',
    'meta': '6e3d4d7bb9b77867116b9f2100e6c7724a1fd638e1dc35e9f2c3740f0ee9c84c',
    'launcher': '513569b89a4b715112a05d48b4207f4f7fa1e1e24de16efb1cddd270ee5432e9',
    'command': '71bd847ba97e884f0dbf3a699af0e0b0a6e2acdb3cab539b8925be72c91fb13e',
    'worker': '3264f17e0a2c986bc3132ca8d4a993a5d36da13cc86146ab1399635d6bc4c858',
    'extensions': 52,
    'modules': ['eye_' + name + '.so' for name in
                'cascade echo16 frame fuse head_vec key4 mix mixup nax ordered parallel parallel4 '
                'pick post rank relevance route8 short tile16'.split()],
}

ACTIVE = {'name': 'q4-koph3q5n',
 'meta': 'de5f68e3db01180b7252f390ba2b756bb99a5ceacc5c756fcc7c937c34b5b493',
 'launcher': 'f55d72d2dffa0d1bd106e14c15a6131cd780fd9156274a08b9bf93f0d60afc7f',
 'command': '892a0a4f239f24bff7bfd485f32c2678c80f2923573cdfbf7c3d67be98ac90a4',
 'worker': '5bed1f7e8494c70be4a6ebd1db11e6efe7f765a25775c6ea23439fdfe19b0bb0',
 'extensions': 53,
 'modules': ['eye_cascade.so',
             'eye_echo16.so',
             'eye_frame.so',
             'eye_fuse.so',
             'eye_head_vec.so',
             'eye_key4.so',
             'eye_mix.so',
             'eye_mixup.so',
             'eye_nax.so',
             'eye_ordered.so',
             'eye_parallel.so',
             'eye_parallel4.so',
             'eye_pick.so',
             'eye_post.so',
             'eye_rank.so',
             'eye_readthread.so',
             'eye_relevance.so',
             'eye_route8.so',
             'eye_short.so',
             'eye_tile16.so']}
