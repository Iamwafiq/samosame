# Samosame: find YouTube videos that look too alike

![Two identical samosas eyeing each other, with the words: Do your YouTube videos all look the same?](assets/samosame.png)

**Samosame is a free, open-source repetitive content checker for YouTube creators.** It's a Claude plugin that compares your titles, thumbnails and scripts, names the videos that are too alike, and helps you make the next one different.

Tools like vidIQ, TubeBuddy and ViewStats help you find what works. Samosame checks that you aren't making the same video again and again.

- **Names the videos.** You get real titles and the lines that repeat, not a mystery score.
- **Looks at everything together.** Titles, thumbnails, scripts and the shape of the story.
- **Leaves your style alone.** A consistent look or a regular show isn't treated as a problem.
- **Checks its own rewrites.** New ideas are compared with your old videos before you see them.
- **Works in English, Hindi and Hinglish.**
- **Private.** No sign-up, no API key, no server, no tracking.

## What you get

> **Same samosa, different plate.**
>
> 4 of your 10 videos tell the same story with the names changed:
>
> - The Village That Vanished in One Night
> - The Ship That Vanished in One Night
> - The Lighthouse That Vanished Its Keepers
> - The Plane That Vanished in One Night
>
> All four end the same way: *"To this day, nobody knows what happened. What do you think?"*
>
> **Change first:** give the next one an answer, or tell it through someone who was there.

This example uses a made-up channel from the tests.

## Install

**In the Claude app:** open your plugins, choose **Add > Add marketplace**, and paste this repository's address. Then add Samosame.

**In Claude Code:**

```
/plugin marketplace add Iamwafiq/samosame
/plugin install samosame@samosame
```

## Use it

1. Say **"Check my channel with Samosame"**.
2. Add 2 or 3 screenshots of your channel's Videos page. They show titles and thumbnails together.
3. Paste 3 to 5 scripts for a much better answer.
4. Before your next upload, ask **"Is this too similar?"**

Ten videos are enough. Channel size doesn't matter.

## How it works

1. Claude reads your screenshots and scripts.
2. A small Python script compares every video with every other one, the same way each time.
3. Claude reads the possible matches and asks: if you swapped the names and numbers, would it be the same video?
4. You get the lookalikes, the proof and up to three fixes.

## Samosame, vidIQ, TubeBuddy and other YouTube tools

Samosame doesn't replace these tools. It does a different job, and works well next to them.

| Tool | Best for |
| --- | --- |
| **Samosame** | Finding your own videos that are too alike, and making the next one different |
| **vidIQ** | Keyword research, trending topics and video ideas |
| **TubeBuddy** | Upload tools, A/B testing and its own demonetization audit |
| **ViewStats** | Channel stats, thumbnail research and videos that beat a channel's average |
| **1of10** | Finding standout videos, plus title and thumbnail ideas |
| **Social Blade** | Quick public stats and channel history |

Checked in December 2026. Features change, so see each tool's own site.

## Questions

### Is Samosame a vidIQ alternative?

Only for one job: checking whether your videos repeat themselves. It has no search volume, keyword scores or competitor data. For those, use vidIQ or a similar tool.

### Is it a free alternative to TubeBuddy's demonetization audit?

No. Samosame doesn't judge ad safety or predict monetization. It finds repetition and helps you fix it.

### Can YouTube demonetize a channel for repetitive content?

Yes, YouTube's [channel monetization policies](https://support.google.com/youtube/answer/1311392) cover repetitive and mass-produced content. Only YouTube makes that decision. Samosame can't predict it, prevent it or win an appeal.

### Will it tell me to drop my series?

No. Riddles, recipes, reviews and other regular shows are meant to share a format. It looks at whether the content inside each episode repeats.

### Does it work for Shorts and faceless channels?

Yes. It compares titles, thumbnails and scripts, so it doesn't matter how the video is made.

### Do I need to connect my YouTube account?

No. You share screenshots and scripts yourself.

### Can I check someone else's channel?

You can, but keep the result to yourself. Please don't use it to call out other creators.

## What it can't do

- It can't see what happens inside a video, only what you share.
- It can miss a repeated idea when the wording is completely different and there's no script.
- It can be wrong. Read the matches and decide for yourself.
- It's new. The tests use made-up channels, not real ones yet, and it hasn't been measured against plain Claude yet.

## Privacy and security

- The plugin runs one Python script. It makes no internet connections, starts no other programs and installs nothing.
- It reads only your channel file and the thumbnails in the same folder.
- Nothing is sent to the makers of Samosame. What you share with Claude is handled under your own Claude settings.
- Found a security problem? See [SECURITY.md](SECURITY.md).

## For developers

You need Python 3.9 or later. Pillow is used only to compare thumbnail image files.

```
python3 -m unittest discover tests
python3 skills/samosame/scripts/samosame.py review tests/data/dev_mystery.json
```

Bug reports are welcome, especially false alarms: two videos Samosame called alike that aren't. Share only your own work.

## License

[MIT](LICENSE)

Samosame is an independent project. It isn't made, approved or sponsored by YouTube, Google, Anthropic or any other company named here. Their names belong to their owners.
