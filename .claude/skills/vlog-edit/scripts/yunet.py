"""The YuNet face model on an NVIDIA card. OpenCV can only run it on the processor; the faces found are the same."""
from functools import cache

import cv2
import numpy as np


@cache
def nvidia():
    """(name, device) of the NVIDIA card, or (None, None): chosen by maker, as DirectML's own first choice is often the Intel one."""
    try:
        import onnxruntime as ort
    except ImportError:  # not Windows
        return None, None
    return next(((d.device.metadata.get("Description", "NVIDIA"), d.ep_options["device_id"]) for d in ort.get_ep_devices()
                 if d.ep_name == "DmlExecutionProvider" and d.device.vendor_id == 0x10DE), (None, None))


def detector(model, size, score, nms, most):
    """Something with OpenCV's detect(image) for pictures of this size."""
    if nvidia()[0]:
        return Card(model, size, score, nms, most)
    return cv2.FaceDetectorYN.create(str(model), "", size, score, nms, most)


def padded(size):
    return tuple((n - 1) // 32 * 32 + 32 for n in size)  # the model takes multiples of 32


@cache
def session(model, size):
    """The model with a fixed picture size, which is much faster, taking the picture as bytes and converting it on the card."""
    import onnx
    import onnxruntime as ort
    from onnx import TensorProto, helper

    net = onnx.load(str(model))
    graph, (w, h) = net.graph, padded(size)
    name = graph.input[0].name
    for out in graph.output:
        out.type.tensor_type.shape.dim[1].dim_param = "n"
    del graph.value_info[:], graph.input[:]
    graph.input.append(helper.make_tensor_value_info("picture", TensorProto.UINT8, [1, h, w, 3]))
    graph.node.insert(0, helper.make_node("Cast", ["picture"], ["floats"], to=TensorProto.FLOAT))
    graph.node.insert(1, helper.make_node("Transpose", ["floats"], [name], perm=[0, 3, 1, 2]))
    options = ort.SessionOptions()
    options.enable_mem_pattern = False  # DirectML needs this
    options.log_severity_level = 3
    made = ort.InferenceSession(net.SerializeToString(), options,
                                providers=[("DmlExecutionProvider", {"device_id": nvidia()[1]})])
    if made.get_providers()[0] != "DmlExecutionProvider":  # onnxruntime would go on slowly without a word
        raise RuntimeError("the face model did not start on the NVIDIA card")
    return made


class Card:
    def __init__(self, model, size, score, nms, most):
        self.net, self.size, self.score, self.nms, self.most = session(model, size), size, score, nms, most
        self.names = [out.name for out in self.net.get_outputs()]

    def detect(self, img):
        """Like cv2.FaceDetectorYN.detect: (1, rows of x, y, w, h, ..., score), or (1, None). The eyes, nose and mouth stay 0."""
        (w, h), (full_w, full_h) = self.size, padded(self.size)
        img = cv2.copyMakeBorder(img, 0, full_h - h, 0, full_w - w, cv2.BORDER_CONSTANT, value=0)
        out = dict(zip(self.names, self.net.run(None, {"picture": img[None]})))
        boxes, scores = [], []
        for step in (8, 16, 32):
            s = np.sqrt(out[f"cls_{step}"].reshape(-1).clip(0, 1) * out[f"obj_{step}"].reshape(-1).clip(0, 1))
            keep = np.nonzero(s >= self.score)[0]
            b = out[f"bbox_{step}"].reshape(-1, 4)[keep]
            row, col = np.divmod(keep, full_w // step)
            bw, bh = np.exp(b[:, 2]) * step, np.exp(b[:, 3]) * step
            boxes.append(np.stack([(col + b[:, 0]) * step - bw / 2, (row + b[:, 1]) * step - bh / 2, bw, bh], 1))
            scores.append(s[keep])
        boxes, scores = np.concatenate(boxes), np.concatenate(scores)
        if not len(scores):
            return 1, None
        keep = [0] if len(scores) == 1 else np.array(cv2.dnn.NMSBoxes(
            boxes.astype(int).tolist(), scores.astype(float).tolist(), self.score, self.nms, 1.0, self.most)).reshape(-1)
        found = np.zeros((len(keep), 15), np.float32)
        found[:, :4], found[:, 14] = boxes[keep], scores[keep]
        return 1, found
