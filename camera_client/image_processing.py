import cv2
import numpy as np
from skimage.metrics import structural_similarity as ssim
import logging

# 设置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def detect_motion(curr_gray, bg_subtractor, threshold=60, min_contour_area=4000):
    try:
        fg_mask = bg_subtractor.apply(curr_gray)
        
        # 使用 NumPy 操作替代 OpenCV 函数以提高效率
        blurred_mask = cv2.GaussianBlur(fg_mask, (5, 5), 0)
        thresh = np.where(blurred_mask > threshold, 255, 0).astype(np.uint8)
        
        # 使用更高效的形态学操作
        kernel = np.ones((3,3), np.uint8)
        dilated_thresh = cv2.dilate(thresh, kernel, iterations=2)
        
        # 使用 RETR_EXTERNAL 为 findContours 提供更好的性能
        contours, _ = cv2.findContours(dilated_thresh, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        
        # 使用 any 和生成器表达式提高效率
        motion_detected = any(cv2.contourArea(contour) > min_contour_area for contour in contours)
        
        return motion_detected
    except Exception as e:
        logging.error(f"Error in detect_motion: {str(e)}")
        return False

def is_similar(image1, image2, similarity_threshold=0.85):
    try:
        # 预先转换为灰度可能会提高 SSIM 的速度
        if len(image1.shape) == 3:
            gray1 = cv2.cvtColor(image1, cv2.COLOR_BGR2GRAY)
        else:
            gray1 = image1
        
        if len(image2.shape) == 3:
            gray2 = cv2.cvtColor(image2, cv2.COLOR_BGR2GRAY)
        else:
            gray2 = image2
        
        score, similarity_map = ssim(gray1, gray2, full=True)
        # A small object can move while the room as a whole still looks the same.
        regions = cv2.resize(similarity_map, (6, 4), interpolation=cv2.INTER_AREA)
        return score > similarity_threshold and regions.min() > similarity_threshold
    except Exception as e:
        logging.error(f"Error in is_similar: {str(e)}")
        return False
