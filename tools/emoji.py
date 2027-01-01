#!/usr/bin/env python3
"""Every picture of a PS3's imagefont.bin as a file of its own.

usage: emoji.py imagefont.bin OUTDIR

original/           as in the file; the pictures of animated ones are _1, _2 and so on
discord/static/     128x128 PNG
discord/animated/   128x128 GIF

Discord takes the name of an emoji from the file name.
"""
import os
import sys

from PIL import Image

from symbols import imagefont

SIDE = 128
MAX_NAME = 32  # Discord's limit

# our names. {code of the first: names of the characters from there on}
NAMES_FROM = {
    # small pictures
    0xf400: 'smile happy open_mouth laugh blush_laugh grin squint sick annoyed sad gloomy sigh dizzy '
            'sweat_smile sweat pout expressionless heart_eyes wink tongue_laugh scrunched distressed sob tear '
            'bawling',
    0xf41b: 'shocked jaw_drop stare surprised scream mask kiss',
    0xf440: 'fist peace hand punch thumbs_up ok_hand pinky horns finger_gun point_up hand_four hand_three '
            'hand_two hand_one hand_zero',
    0xf460: 'beating_heart two_hearts heart_break cupid red_heart spade club diamond exclamation '
            'double_exclamation question question_exclamation',
    0xf46d: 'light_bulb boom splash drop dash flower_swirl skull',
    0xf476: 'sparkles fire eighth_note quarter_note eighth_note_down half_note_down notes notes_down',
    0xf48d: 'lips tongue mouth nose',
    0xf493: 'ear foot feet',
    0xf49f: 'sun clouds umbrella rainbow umbrella_rain snowman thunder cyclone',
    0xf4a8: 'umbrella_closed snowflake',
    0xf4b7: 'bouquet ring ribbon gift birthday_cake money_bag yen dollar',
    0xf4d0: 'traffic_light traffic_light_green train car',
    0xf4d6: 'suv bus ship sailboat plane bicycle fire_truck ambulance police_car bullet_train',
    0xf4f0: 'sunflower tulip maple_leaf cherry_blossom seedling four_leaf_clover leaf fallen_leaf cactus',
    0xf504: 'burger spaghetti curry sushi pancakes fried_egg meat cheese',
    0xf517: 'coffee',
    0xf526: 'tomato eggplant bell_pepper cucumber cabbage radish carrot potato corn chestnut garlic chili',
    0xf53b: 'lemon banana apple cherries watermelon watermelon_slice melon grapes strawberry orange kiwi',
    0xf555: 'donut pudding soft_serve ice_cream chocolate candy lollipop cake',
    0xf56c: 'controller baseball golf golf_club tennis soccer skis bowling boxing',
    0xf595: 'flip_phone telephone love_letter memo pencil paintbrush clock watch hourglass monitor laptop '
            'camera book movie_camera',
    0xf5b4: 'hammer pliers wrench lock plug dice balloon disc crown kettle microphone headphones palette '
            'chair',
    0xf5c3: 'bell key christmas_tree',
    0xf5ce: 'trumpet guitar violin',
    0xf5d8: 'dress shirt',
    0xf5db: 'hat purse briefcase bag',
    0xf5e0: 'shoe high_heel coin_purse',
    0xf5e4: 'glasses',
    0xf5f4: 'restroom fork_knife hot_spring castle school house',
    0xf5fb: 'building hospital',
    0xf5ff: 'wave mountain fountain',
    0xf614: 'police_officer',
    0xf634: 'hatching_egg chick dog cat rabbit monkey mouse chicken cow pig horse crocodile frog',
    0xf642: 'snake camel squirrel turtle crab snail penguin fish shark koi',
    0xf66e: 'butterfly dragonfly bee beetle stag_beetle',
    0xf685: 'earth',
    0xf698: 'turn_down turn_right turn_up turn_left arrow_up arrow_left arrow_down arrow_right',
    0xf6ad: 'refresh loop',
    0xf6d4: 'aries taurus gemini cancer leo virgo libra scorpio sagittarius capricorn aquarius pisces',
    0xf6f5: 'warning',
    # labels that custom firmware uses
    0xf433: 'label_pkg',
    0xf439: 'label_cf label_ms label_sd label_bd',
    0xf43f: 'label_dvd',
    0xf44f: 'label_hdd label_hdd0 label_hdd1',
    0xf45a: 'label_usb label_usb0 label_usb1 label_usb2 label_usb3 label_usb4',
    0xf474: 'label_usb5 label_usb6',
    0xf4cb: 'label_cpu label_lv1 label_lv2 label_syscon label_rsx',
    0xf4d4: 'label_info label_sysrom',
    0xf4e0: 'label_ftp label_rap label_rif',
    0xf54e: 'label_cobra',
    0xf567: 'label_ps2 label_ps3',
    0xf58c: 'label_save',
    0xf5ab: 'label_dump label_flash label_flash1 label_flash2 label_flash3 label_coreos',
    0xf5c8: 'label_net',
    0xf5cc: 'label_all label_nor',
    0xf5d2: 'label_nand',
    0xf5df: 'label_note',
    0xf5e7: 'label_sys',
    # buttons, logos and status icons
    0xf880: 'circle cross square triangle dpad_up dpad_down dpad_left dpad_right l1 l2 l3 r1 r2 r3 select '
            'start',
    0xf892: 'ps_button l2_or_left r2_or_right logo_playstation logo_ps4 logo_ps3 logo_psvita logo_psp '
            'logo_psn psn store ps_plus move',
    0xf8a0: 'mute volume_low volume_mid volume_high mic_mute hq arrow_small battery_empty battery_low '
            'battery_half battery_full battery_charging trophy_bronze trophy_silver trophy_gold '
            'trophy_platinum caps maj keyboard pointer target dot_blue plus_gold headset saturn select_text '
            'start_text l2_left_right_r2 l3_press left_stick right_stick analog_button',
}


def character_names():
    """{character: name}"""
    result = {}
    for first, names in NAMES_FROM.items():
        for character, name in enumerate(names.split(), first):
            assert character not in result, hex(character)
            result[character] = name
    assert len(set(result.values())) == len(result)
    return result


def fit_in_square(picture):
    """as large as it fits, centred. The size changes with the colours multiplied by the opacity, so that no dark edge
    appears"""
    scale = min(SIDE / picture.width, SIDE / picture.height)
    size = (max(1, round(picture.width * scale)), max(1, round(picture.height * scale)))
    picture = picture.convert('RGBa').resize(size, Image.LANCZOS).convert('RGBA')
    square = Image.new('RGBA', (SIDE, SIDE), (0, 0, 0, 0))
    square.paste(picture, ((SIDE - picture.width) // 2, (SIDE - picture.height) // 2))
    return square


def save_animation(path, pictures):
    frames = [fit_in_square(picture) for picture in pictures]
    for frame in frames:  # a GIF's points are either visible or not
        frame.putalpha(frame.getchannel('A').point(lambda opacity: 255 if opacity > 127 else 0))
    frames[0].save(path, save_all=True, append_images=frames[1:], duration=500 if len(frames) < 4 else 300, loop=0,
                   disposal=2)


def main():
    symbols = imagefont(sys.argv[1])
    out = sys.argv[2]
    names = character_names()
    for folder in ('original', 'discord/static', 'discord/animated'):
        os.makedirs(f'{out}/{folder}', exist_ok=True)

    originals = static = animated = largest = 0
    for character, pictures in sorted(symbols.items()):
        name = 'ps3_' + names.get(character, f'{character:x}')
        assert len(name) <= MAX_NAME
        for i, picture in enumerate(pictures, 1):
            number = f'_{i}' if len(pictures) > 1 else ''
            picture.save(f'{out}/original/{name}{number}.png', optimize=True)
            originals += 1
        if len(pictures) == 1:
            path = f'{out}/discord/static/{name}.png'
            fit_in_square(pictures[0]).save(path, optimize=True)
            static += 1
        else:
            path = f'{out}/discord/animated/{name}.gif'
            save_animation(path, pictures)
            animated += 1
        largest = max(largest, os.path.getsize(path))
    print(len(symbols), 'symbols:', originals, 'original pictures,', static, 'static and', animated,
          'animated for Discord, largest', largest, 'bytes; without a name:',
          [hex(character) for character in symbols if character not in names], 'not in this file:',
          [hex(character) for character in names if character not in symbols])


if __name__ == '__main__':
    main()
