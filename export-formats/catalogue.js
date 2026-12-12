export const formatGroups = [
  {
    name: 'Audio files',
    formats: [
      {
        slug: 'wav', name: 'WAV', shownByDefault: true,
        title: 'How to export WAV samples',
        description: 'Record each note and velocity as its own WAV file in Syphon. Drop a hit into a track or load a set of samples into a drum rack.',
      },
      {
        slug: 'aiff', name: 'AIFF', shownByDefault: true,
        title: 'How to export AIFF samples',
        description: 'Capture a synth as individual AIFF files in Syphon and carry its sustain loops into a sampler that reads AIFF loop markers.',
      },
      {
        slug: 'flac', name: 'FLAC',
        title: 'How to export FLAC samples',
        description: 'Save a set of synth samples as losslessly compressed FLAC files in Syphon. Each take keeps the same audio as a WAV at the same bit depth.',
      },
    ],
  },
  {
    name: 'Instrument libraries',
    formats: [
      {
        slug: 'sfz', name: 'SFZ', shownByDefault: true,
        title: 'How to make an SFZ instrument',
        description: 'Sample a patch in Syphon, map its velocity layers and round robins, and open the finished instrument in an SFZ player such as sforzando.',
      },
      {
        slug: 'decent-sampler', name: 'Decent Sampler', shownByDefault: true,
        title: 'How to make a Decent Sampler preset',
        description: 'Turn a synth patch or recording into a playable Decent Sampler preset with Syphon. Move the preset and its samples together to play it on another device.',
      },
      {
        slug: 'soundfont-2', name: 'SoundFont 2',
        title: 'How to make a SoundFont 2 bank',
        description: 'Use Syphon to pack sampled instruments and their velocity layers into one SF2 bank, then select and play a preset in a SoundFont player.',
      },
    ],
  },
  {
    name: 'DAW samplers',
    formats: [
      {
        slug: 'ableton-sampler', name: 'Ableton Sampler',
        title: 'How to make an Ableton Sampler preset',
        description: 'Record a patch with Syphon and load it on a MIDI track in Ableton Live. The Sampler preset maps your WAV files to keys and velocity layers.',
      },
      {
        slug: 'bitwig-multisample', name: 'Bitwig Multisample',
        title: 'How to make a Bitwig Multisample',
        description: 'Build a multisampled instrument for Bitwig Studio with Syphon. One .multisample file holds the recordings, key ranges and velocity layers.',
      },
      {
        slug: 'drambo-sampler', name: 'Drambo Sampler',
        title: 'How to make a Drambo Sampler preset',
        description: 'Capture a patch in Syphon and import it into Drambo’s Sampler module. Put the preset and WAV files where Drambo can find every zone.',
      },
      {
        slug: 'logic-exs24', name: 'Logic EXS24',
        title: 'How to make an EXS24 instrument for Logic Pro',
        description: 'Use Syphon to export an EXS24 instrument and its samples, then open it in Logic Pro’s Sampler with its key mapping, layers and release.',
      },
    ],
  },
  {
    name: 'Hardware and kits',
    formats: [
      {
        slug: 'akai-mpc-keygroup', name: 'Akai MPC Keygroup',
        title: 'How to make an Akai MPC keygroup program',
        description: 'Turn a synth patch into a four-layer XPM keygroup program with Syphon. Copy the program and its samples together to an MPC that loads XPM files.',
      },
      {
        slug: 'koala-kit', name: 'Koala Kit',
        title: 'How to make a kit for Koala Sampler',
        description: 'Record up to 16 one-shots in Syphon and import them into Koala Sampler as a kit. Each sound gets its own labelled pad.',
      },
      {
        slug: 'op1-synth', name: 'OP-1 Synth',
        title: 'How to make a synth patch for the original OP-1',
        description: 'Sample a note in Syphon, save it as an OP-1 Synth patch, and transfer it by USB to play it across the original OP-1 keyboard.',
      },
      {
        slug: 'op1-drum', name: 'OP-1 Drum',
        title: 'How to make a drum kit for the original OP-1',
        description: 'Use Syphon to put up to 24 hits in one OP-1 Drum patch. Copy the kit to the original OP-1 and trigger each slice from its own key.',
      },
    ],
  },
]
