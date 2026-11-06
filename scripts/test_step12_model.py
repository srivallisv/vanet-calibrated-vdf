import os
import sys

# Suppress TF logs
os.environ["TF_CPP_MIN_LOG_LEVEL"] = "2"

import numpy as np
import pandas as pd
import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers
import sklearn
import yaml
import pyarrow

print("Imports successful:")
print(f"  numpy: {np.__version__}")
print(f"  pandas: {pd.__version__}")
print(f"  tensorflow: {tf.__version__}")
print(f"  sklearn: {sklearn.__version__}")
print(f"  yaml: {yaml.__version__}")
print(f"  pyarrow: {pyarrow.__version__}")

# Small CPU computation
a = tf.constant([[1.0, 2.0], [3.0, 4.0]])
b = tf.constant([[5.0, 6.0], [7.0, 8.0]])
c = tf.matmul(a, b)
print(f"TensorFlow CPU computation result:\n{c.numpy()}")

def build_model(input_shape, num_outputs):
    inputs = layers.Input(shape=input_shape)
    x = layers.Conv1D(filters=64, kernel_size=3)(inputs)
    x = layers.BatchNormalization()(x)
    x = layers.MaxPooling1D(pool_size=2)(x)
    x = layers.Dropout(0.3)(x)
    x = layers.LSTM(64)(x)
    x = layers.Dropout(0.3)(x)
    x = layers.Dense(32, activation="relu")(x)
    outputs = layers.Dense(num_outputs, activation="sigmoid")(x)
    model = keras.Model(inputs=inputs, outputs=outputs)
    return model

# Model 1: 7 x 29, 2 outputs
m1 = build_model((7, 29), 2)
m1_params = sum(tf.keras.backend.count_params(w) for w in m1.trainable_weights)
print(f"\n--- Model 1 (7x29 -> 2 outputs) ---")
m1.summary()
print(f"Trainable parameters: {m1_params}")

# Model 2: 7 x 23, 1 output
m2 = build_model((7, 23), 1)
m2_params = sum(tf.keras.backend.count_params(w) for w in m2.trainable_weights)
print(f"\n--- Model 2 (7x23 -> 1 output) ---")
m2.summary()
print(f"Trainable parameters: {m2_params}")

assert m1_params == 40930, f"Expected 40930, got {m1_params}"
assert m2_params == 39745, f"Expected 39745, got {m2_params}"
print("\nAll parameter count checks PASSED!")
