from django.shortcuts import render, redirect
from django.core.files.storage import FileSystemStorage
from django.conf import settings
from django.core.mail import EmailMessage
import numpy as np
import os
import cv2
from tensorflow.keras.preprocessing import image
from tensorflow.keras import layers, Model
from tensorflow.keras.models import load_model

REGISTERED_USERS = {}
RECEIVER_EMAILS = set()

ADMIN_EMAIL = "shaik.ktaj@gmail.com"


def index(request):
    return render(request, 'index.html')


def register(request):
    return render(request, 'Register.html')


def RegisterAction(request):

    if request.method == 'POST':

        email = request.POST.get('email')
        password = request.POST.get('password')

        if email != ADMIN_EMAIL and email not in RECEIVER_EMAILS:
            return render(request, 'Register.html',
                          {'msg': 'This email was not used as receiver email during encoding'})

        if email in REGISTERED_USERS:
            return render(request, 'Register.html',
                          {'msg': 'Email already registered'})

        REGISTERED_USERS[email] = password

        return render(request, 'index.html',
                      {'msg': 'Registration Successful. Please Login.'})

    return redirect('/')


def LogAction(request):

    if request.method == 'POST':

        email = request.POST.get('username')
        pwd = request.POST.get('password')

        if email == ADMIN_EMAIL:

            if email in REGISTERED_USERS and REGISTERED_USERS[email] == pwd:

                request.session['user_email'] = email
                request.session['role'] = 'admin'

                return render(request, 'AdminHome.html')

            else:

                return render(request, 'index.html',
                              {'msg': 'Admin Login Failed'})

        if email in REGISTERED_USERS and REGISTERED_USERS[email] == pwd:

            if email in RECEIVER_EMAILS:

                request.session['user_email'] = email
                request.session['role'] = 'receiver'

                return render(request, 'BrowseDecode.html')

            else:

                return render(request, 'index.html',
                              {'msg': 'You are not authorized receiver'})

        return render(request, 'index.html',
                      {'msg': 'Invalid Email or Password'})

    return redirect('/')


def home(request):

    if 'user_email' not in request.session:
        return redirect('/')

    return render(request, 'AdminHome.html')


def encode(request):

    if 'user_email' not in request.session:
        return redirect('/')

    if request.session.get('role') != 'admin':
        return redirect('/')

    return render(request, 'Encode.html')


def decode(request):

    if 'user_email' not in request.session:
        return redirect('/')

    return render(request, 'BrowseDecode.html')


char_set = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 '
char_to_index = {char: idx for idx, char in enumerate(char_set)}
index_to_char = {idx: char for idx, char in enumerate(char_set)}

MAX_LEN = 50


def text_to_one_hot(text, text_length):

    one_hot = np.zeros((text_length, len(char_to_index)))

    for i, char in enumerate(text):

        if i >= text_length:
            break

        if char in char_to_index:
            one_hot[i, char_to_index[char]] = 1

    return one_hot


def pad_with_length(text, max_len):

    length_str = str(len(text)).zfill(2)
    combined = length_str + text

    return combined.ljust(max_len)


def extract_original_text(decoded):

    try:

        msg_len = int(decoded[:2])
        clean = decoded[2:2 + msg_len]

        clean = ''.join(
            c for c in clean if c in char_to_index
        )

        return clean.strip()

    except:

        return decoded.strip()


def build_encoder(input_shape, text_length, vocab_size):

    image_input = layers.Input(shape=input_shape)
    text_input = layers.Input(shape=(text_length, vocab_size))

    x = layers.Conv2D(8, (3, 3), activation='relu', padding='same')(image_input)
    x = layers.MaxPooling2D()(x)
    x = layers.Flatten()(x)

    text_flat = layers.Flatten()(text_input)

    x = layers.Concatenate()([x, text_flat])

    x = layers.Dense(int(np.prod(input_shape)), activation='sigmoid')(x)

    output = layers.Reshape(input_shape)(x)

    return Model([image_input, text_input], output)


def build_decoder(input_shape, text_length, vocab_size):

    image_input = layers.Input(shape=input_shape)

    x = layers.Conv2D(8, (3, 3), activation='relu', padding='same')(image_input)
    x = layers.MaxPooling2D()(x)
    x = layers.Flatten()(x)

    text_output = layers.Dense(text_length * vocab_size, activation='softmax')(x)

    text_output = layers.Reshape((text_length, vocab_size),
                                 name="decoded_text")(text_output)

    img_output = layers.Dense(int(np.prod(input_shape)), activation='sigmoid')(x)

    img_output = layers.Reshape(input_shape,
                                name="reconstructed_image")(img_output)

    return Model(image_input, [text_output, img_output])


def EncodeAction(request):

    if request.method == 'POST' and request.FILES.get('file'):

        if 'user_email' not in request.session:
            return redirect('/')

        message = request.POST.get('message', '').strip()
        receiver_email = request.POST.get('receiver_email', '').strip()

        if len(message) < 1 or len(message) > 50:
            return render(request, 'Encode.html',
                          {'data': 'Message length must be between 1 and 50 characters'})

        if receiver_email == '':
            return render(request, 'Encode.html',
                          {'data': 'Please enter receiver email'})

        RECEIVER_EMAILS.add(receiver_email)

        padded_message = pad_with_length(message, MAX_LEN)

        fs = FileSystemStorage(location=settings.UPLOAD_DIR)

        uploaded_file = request.FILES['file']

        base, ext = os.path.splitext(uploaded_file.name)

        if ext == '':
            ext = '.png'

        filename = fs.save(base + ext, uploaded_file)

        filepath = os.path.join(settings.UPLOAD_DIR, filename)

        img = image.load_img(filepath, target_size=(32, 32))

        img_array = image.img_to_array(img) / 255.0

        encoded_text = text_to_one_hot(padded_message, MAX_LEN)

        input_shape = (32, 32, 3)

        encoder = build_encoder(input_shape, MAX_LEN, len(char_to_index))
        decoder = build_decoder(input_shape, MAX_LEN, len(char_to_index))

        encoded_image = encoder.output

        decoded_text, reconstructed_img = decoder(encoded_image)

        full_model = Model([encoder.input[0], encoder.input[1]],
                           [decoded_text, reconstructed_img])

        full_model.compile(
            optimizer='adam',
            loss=['categorical_crossentropy', 'mse']
        )

        train_img = np.expand_dims(img_array, 0)
        train_txt = np.expand_dims(encoded_text, 0)

        full_model.fit(
            [train_img, train_txt],
            [train_txt, train_img],
            epochs=3,
            batch_size=1,
            verbose=0
        )

        model_path = os.path.join(settings.MEDIA_ROOT,
                                  'encoder_decoder_model.h5')

        full_model.save(model_path)

        encoded_img = encoder.predict([train_img, train_txt], verbose=0)

        stegano_small = (encoded_img[0] * 255).astype(np.uint8)

        original_img = cv2.imread(filepath)
        orig_h, orig_w = original_img.shape[:2]

        stegano_large = cv2.resize(
            stegano_small,
            (orig_w, orig_h),
            interpolation=cv2.INTER_NEAREST
        )

        stegano_name = "stegano_" + base + ".png"

        stegano_path = os.path.join(settings.UPLOAD_DIR, stegano_name)

        cv2.imwrite(stegano_path, cv2.cvtColor(stegano_large, cv2.COLOR_RGB2BGR))

        try:

            email_msg = EmailMessage(
                subject='Steganography Image',
                body='Your stego image is attached.',
                to=[receiver_email]
            )

            email_msg.attach_file(stegano_path)

            email_msg.send()

            msg = 'Successfully sent to receiver mail'

        except Exception as e:

            msg = f'Encoded but email failed: {e}'

        return render(request, 'Encode.html', {
            'data': msg,
            'image_url': settings.MEDIA_URL + 'uploads/' + stegano_name
        })

    return render(request, 'Encode.html')


def DecodeAction(request):

    if request.method == 'POST' and request.FILES.get('file'):

        if 'user_email' not in request.session:
            return redirect('/')

        fs = FileSystemStorage(location=settings.UPLOAD_DIR)

        uploaded_file = request.FILES['file']
        filename = fs.save(uploaded_file.name, uploaded_file)

        filepath = os.path.join(settings.UPLOAD_DIR, filename)

        model_path = os.path.join(settings.MEDIA_ROOT,
                                  'encoder_decoder_model.h5')

        if not os.path.exists(model_path):
            return render(request, 'BrowseDecode.html',
                          {'data': 'Model Not Found. Please Encode First.'})

        full_model = load_model(model_path, compile=False)

        img = image.load_img(filepath, target_size=(32, 32))
        img_array = image.img_to_array(img) / 255.0
        img_array = np.expand_dims(img_array, 0)

        dummy_text = np.zeros((1, MAX_LEN, len(char_to_index)))

        decoded_text_pred, reconstructed_img = full_model.predict(
            [img_array, dummy_text],
            verbose=0
        )

        decoded_indices = np.argmax(decoded_text_pred, axis=-1)

        raw_decoded = ''.join(
            [index_to_char[idx] for idx in decoded_indices[0]]
        )

        decoded_text = extract_original_text(raw_decoded)

        # ===== RECOVER COVER IMAGE =====
        cover_small = (reconstructed_img[0] * 255).astype(np.uint8)

        # get original stego size
        original_img = cv2.imread(filepath)
        h, w = original_img.shape[:2]

        cover_large = cv2.resize(
            cover_small,
            (w, h),
            interpolation=cv2.INTER_NEAREST
        )

        cover_name = "recovered_" + filename
        cover_path = os.path.join(settings.UPLOAD_DIR, cover_name)

        cv2.imwrite(cover_path, cv2.cvtColor(cover_large, cv2.COLOR_RGB2BGR))

        return render(request, 'Decode.html', {
            'data': decoded_text,
            'image_url': settings.MEDIA_URL + 'uploads/' + filename,
            'cover_url': settings.MEDIA_URL + 'uploads/' + cover_name
        })

    return render(request, 'BrowseDecode.html')