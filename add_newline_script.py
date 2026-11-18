import os

def add_newline_to_files(root_dir):
    for root, dirs, files in os.walk(root_dir):
        for file in files:
            if file.endswith('.py'):
                filepath = os.path.join(root, file)
                with open(filepath, 'r+', encoding='utf-8') as f:
                    content = f.read().rstrip('\r\n')
                    f.seek(0)
                    f.truncate()
                    f.write(content + '\n')

if __name__ == '__main__':
    add_newline_to_files('D:/XR/StreamXR')
