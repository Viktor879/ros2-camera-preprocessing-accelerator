"""ROS 2 bridge. Run from the project root with python3 -m host.ros2_node."""
import argparse
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from host.driver import Camera, fill_message, unpack_mono8
from host.make_map import calibration


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', type=Path, default=Path('host/example.json'))
    parser.add_argument('--map', type=Path, help='optional external packed map')
    parser.add_argument('--overlay', help='PYNQ bitstream with matching .hwh and CAM1 IP')
    parser.add_argument('--ip', default='camera_top_0')
    args, ros_args = parser.parse_known_args()
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from sensor_msgs.msg import Image
    cfg = json.loads(args.config.read_text())
    words = (np.fromfile(args.map, dtype='<u4').reshape(cfg['output_hw'])
             if args.map else calibration(cfg))
    mmio, alloc = None, None
    if args.overlay:
        from pynq import Overlay, allocate
        overlay = Overlay(args.overlay)
        mmio, alloc = getattr(overlay, args.ip).mmio, allocate
    engine = Camera(tuple(cfg['source_hw']), tuple(cfg['resized_hw']), words, mmio, alloc)
    rclpy.init(args=ros_args)
    node = rclpy.create_node('cam1_preprocessor')
    pub = node.create_publisher(Image, 'image_rect', qos_profile_sensor_data)
    node.get_logger().info('CAM1 overlay' if mmio else 'NumPy reference backend')
    def callback(msg):
        start = perf_counter()
        try:
            frame = unpack_mono8(msg)
            out = engine.run(frame)
            pub.publish(fill_message(Image(), msg, out))
        except (ValueError, RuntimeError, TimeoutError) as exc:
            node.get_logger().error(str(exc))
            return
        node.get_logger().debug(
            f'callback_ms={(perf_counter()-start)*1000:.2f} kernel_cycles={engine.last_cycles}')
    node.create_subscription(Image, 'image_raw', callback, qos_profile_sensor_data)
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
