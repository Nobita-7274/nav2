"""
Guard Bringup Launch File for Real Robot (Perfect TF Alignment Version)
"""

import os

from ament_index_python.packages import get_package_share_directory, get_package_prefix

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, ExecuteProcess
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, Command
from launch.conditions import IfCondition

from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    nav_pkg_dir = get_package_share_directory('cubot_guard_navigation')
    nav_pkg_prefix = get_package_prefix('cubot_guard_navigation')
    nav2_bringup_pkg_dir = get_package_share_directory('nav2_bringup')

    nav2_params_file = os.path.join(nav_pkg_dir, 'config', 'nav2_params.yaml')
    p2l_params_file = os.path.join(nav_pkg_dir, 'config', 'pointcloud_to_laserscan.yaml')
    rviz_config_file = os.path.join(nav_pkg_dir, 'config', 'rviz_nav2.rviz')
    default_urdf = os.path.join(nav_pkg_dir, 'urdf', 'guard.xacro')
    default_map_file = os.path.join(nav_pkg_dir, 'maps', 'hallway.yaml')

    use_sim_time = LaunchConfiguration('use_sim_time')
    use_rviz = LaunchConfiguration('use_rviz')
    autostart = LaunchConfiguration('autostart')
    urdf_file = LaunchConfiguration('urdf')
    pose_topic = LaunchConfiguration('pose_topic')
    odom_topic = LaunchConfiguration('odom_topic')
    map_yaml_file = LaunchConfiguration('map')

    joint_state_publisher = Node(
        package='joint_state_publisher',
        executable='joint_state_publisher',
        name='joint_state_publisher',
        parameters=[{'use_sim_time': use_sim_time}],
    )

    robot_state_publisher = Node(
        package='robot_state_publisher',
        executable='robot_state_publisher',
        name='robot_state_publisher',
        output='screen',
        parameters=[{
            'robot_description': ParameterValue(Command(['xacro ', urdf_file]), value_type=str),
            'use_sim_time': use_sim_time,
        }]
    )

    # 1. 恢复 camera_init 为 0 (不再从这里折腾全局系)
    static_tf_odom_camera_init = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='odom_to_camera_init',
        arguments=['0', '0', '0', '0', '0', '0', 'odom', 'camera_init'],
        parameters=[{'use_sim_time': use_sim_time}],
    )

    # 2. 声明 FAST-LIO 的传感器(body)挂载在 URDF 的雷达位(lidar_link)上
    static_tf_lidar_body = Node(
        package='tf2_ros',
        executable='static_transform_publisher',
        name='lidar_to_body',
        arguments=['0', '0', '0', '0', '0', '0', 'lidar_link', 'body'],
        parameters=[{'use_sim_time': use_sim_time}],
    )

    odom_relay_script = os.path.join(nav_pkg_prefix, 'lib', 'cubot_guard_navigation', 'odom_relay_node.py')
    odom_relay_node = ExecuteProcess(
        cmd=['python3', odom_relay_script, 
             '--ros-args', '-p', ['use_sim_time:=', use_sim_time]], 
        output='screen'
    )

    pose_to_tf_script = os.path.join(nav_pkg_prefix, 'lib', 'cubot_guard_navigation', 'pose_to_tf_node.py')
    pose_to_tf_node = ExecuteProcess(
        cmd=['python3', pose_to_tf_script,
             '--ros-args', 
             '-p', ['pose_topic:=', pose_topic], 
             '-p', ['odom_topic:=', odom_topic],
             '-p', 'map_frame:=map', 
             '-p', 'odom_frame:=odom', 
             '-p', ['use_sim_time:=', use_sim_time]], 
        output='screen',
    )

    # 3. 转为接收全局点云 /cloud_registered，并移除 target_frame 覆写以遵从 yaml 配置中的 base_link
    pointcloud_to_laserscan_node = Node(
        package='pointcloud_to_laserscan',
        executable='pointcloud_to_laserscan_node',
        name='pointcloud_to_laserscan',
        parameters=[p2l_params_file, 
                    {'use_sim_time': use_sim_time}],
        remappings=[('cloud_in', '/cloud_registered'), ('scan', '/scan')],
        output='screen',
    )

    map_server_node = Node(
        package='nav2_map_server',
        executable='map_server',
        name='map_server',
        output='screen',
        parameters=[{'use_sim_time': use_sim_time}, 
                    {'yaml_filename': map_yaml_file}],
    )

    map_lifecycle_manager = Node(
        package='nav2_lifecycle_manager',
        executable='lifecycle_manager',
        name='lifecycle_manager_map',
        output='screen',
        parameters=[{'use_sim_time': use_sim_time},
                    {'autostart': True},
                    {'node_names': ['map_server']}]
    )

    nav2_navigation_cmd = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(nav2_bringup_pkg_dir, 'launch', 'navigation_launch.py')
        ),
        launch_arguments={
            'use_sim_time': use_sim_time,
            'params_file': nav2_params_file,
            'autostart': autostart,
            'use_composition': 'False',
        }.items()
    )

    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        arguments=['-d', rviz_config_file],
        parameters=[{'use_sim_time': use_sim_time}],
        condition=IfCondition(use_rviz),
    )

    ld = LaunchDescription()

    ld.add_action(DeclareLaunchArgument('use_sim_time', default_value='false'))
    ld.add_action(DeclareLaunchArgument('use_rviz', default_value='true'))
    ld.add_action(DeclareLaunchArgument('autostart', default_value='true'))
    ld.add_action(DeclareLaunchArgument('urdf', default_value=default_urdf))
    ld.add_action(DeclareLaunchArgument('pose_topic', default_value='/posestamped'))
    ld.add_action(DeclareLaunchArgument('odom_topic', default_value='/Odometry'))
    ld.add_action(DeclareLaunchArgument('map', default_value=default_map_file))

    ld.add_action(joint_state_publisher)
    ld.add_action(robot_state_publisher)
    ld.add_action(static_tf_odom_camera_init)
    ld.add_action(static_tf_lidar_body)       
    ld.add_action(odom_relay_node)
    ld.add_action(pose_to_tf_node)
    ld.add_action(pointcloud_to_laserscan_node)
    
    ld.add_action(map_server_node)
    ld.add_action(map_lifecycle_manager)
    ld.add_action(nav2_navigation_cmd)
    
    ld.add_action(rviz_node)

    return ld
