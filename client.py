import socket
import os
import sys
import struct

class FileClient:
    """
    A class-based TCP file client that connects to the FileServer
    and can perform multiple 'send' and 'get' operations.
    """

    BUFFER_SIZE = 65536  # 64KB

    def __init__(self, host='127.0.0.1', port=50000):
        self.host = host
        self.port = port
        self.sock = None

    def connect(self):
        """Establishes a connection to the server."""
        try:
            print(f"[*] Connecting to {self.host}:{self.port}...")
            self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.sock.connect((self.host, self.port))
            print("[+] Connected.")
            return True
        except socket.error as e:
            print(f"Socket connection error: {e}")
            self.sock = None
            return False

    def close(self):
        """Closes the connection."""
        if self.sock:
            print("[-] Closing connection.")
            self.sock.close()
            self.sock = None

    def send_file(self, local_path, remote_path):
        """Sends a single file (OpCode 1)."""
        if not self.sock:
            print("[ERROR] Not connected.")
            return False
        
        if not os.path.isfile(local_path):
            print(f"[ERROR] Local file not found: '{local_path}'. Skipping.")
            return False
            
        filesize = os.path.getsize(local_path)
        if filesize > 0xFFFFFFFF: # 4GB limit
            print(f"[WARN] File {local_path} is > 4GB. Skipping.")
            return False

        print(f"\n[*] Sending file: {local_path} -> {remote_path} ({filesize} bytes)")
        
        op_code_byte = struct.pack('>B', 1) # OpCode 1
        filesize_bytes = struct.pack('>L', filesize)
        remote_path_bytes = remote_path.encode('utf-8')
        
        header_payload = op_code_byte + filesize_bytes + remote_path_bytes
        payload_len = len(header_payload)
        
        if payload_len > 0xFFFFFF: # 3-byte limit
             print(f"[ERROR] Header for {local_path} is too large. Skipping.")
             return False
             
        header_len_bytes = struct.pack('>L', payload_len)[1:]

        try:
            self.sock.sendall(header_len_bytes)
            self.sock.sendall(header_payload)
            
            ack = self.sock.recv(1)
            if not ack or ack != b'\x00':
                print("[ERROR] Server did not acknowledge. Aborting file.")
                return False
                
            print("[*] Server ACK. Sending file data...")
            
            with open(local_path, 'rb') as f:
                while True:
                    data = f.read(self.BUFFER_SIZE)
                    if not data: break
                    self.sock.sendall(data)
                    
            print(f"[SUCCESS] File sent: {local_path}")
            return True
            
        except socket.error as e:
            print(f"[ERROR] Socket error sending {local_path}: {e}")
            return False

    def get_file(self, remote_path, local_path):
        """Requests a single file (OpCode 2)."""
        if not self.sock:
            print("[ERROR] Not connected.")
            return False
            
        print(f"\n[*] Requesting file: {remote_path} -> {local_path}")
        
        op_code_byte = struct.pack('>B', 2) # OpCode 2
        filesize_bytes = struct.pack('>L', 0) # 0 for 'get'
        remote_path_bytes = remote_path.encode('utf-8')
        
        header_payload = op_code_byte + filesize_bytes + remote_path_bytes
        payload_len = len(header_payload)

        if payload_len > 0xFFFFFF: # 3-byte limit
             print(f"[ERROR] Header for {remote_path} is too large. Skipping.")
             return False
             
        header_len_bytes = struct.pack('>L', payload_len)[1:]

        try:
            self.sock.sendall(header_len_bytes)
            self.sock.sendall(header_payload)
            
            status = self.sock.recv(1)
            if not status:
                print("[ERROR] Server closed connection.")
                return False
            
            filesize_data = self.sock.recv(4)
            if not filesize_data:
                print("[ERROR] Server did not send filesize.")
                return False
            filesize = struct.unpack('>L', filesize_data)[0]
                
            if status == b'\x01':
                print("[ERROR] Server reported: File not found or access denied.")
                return False
            
            print(f"[*] Server ACK. Receiving file ({filesize} bytes)...")
            
            dir_name = os.path.dirname(local_path)
            if dir_name:
                os.makedirs(dir_name, exist_ok=True)
                
            bytes_received = 0
            with open(local_path, 'wb') as f:
                while bytes_received < filesize:
                    bytes_to_read = min(self.BUFFER_SIZE, filesize - bytes_received)
                    data = self.sock.recv(bytes_to_read)
                    if not data:
                        print("[ERROR] Connection lost during file transfer.")
                        return False
                    f.write(data)
                    bytes_received += len(data)

            if bytes_received == filesize:
                print(f"[SUCCESS] File received: {local_path}")
                return True
            else:
                print(f"[FAILURE] Incomplete file: {local_path}")
                return False

        except socket.error as e:
            print(f"[ERROR] Socket error receiving {remote_path}: {e}")
            return False

def main():
    """Parses command-line arguments and uses the FileClient."""
    args = sys.argv[1:]
    if not args or len(args) % 3 != 0:
        print("Usage: python client.py [send <local> <remote>] [get <remote> <local>] ...")
        print("Example: python client.py send file.txt /tmp/file.txt get /etc/hosts my_hosts.txt")
        sys.exit(1)

    # Instantiate the client
    client = FileClient()

    try:
        # Connect once
        if not client.connect():
            sys.exit(1)
            
        # Process all commands
        i = 0
        while i < len(args):
            mode = args[i]
            path1 = args[i+1]
            path2 = args[i+2]
            
            success = False
            if mode == 'send':
                success = client.send_file(local_path=path1, remote_path=path2)
            elif mode == 'get':
                success = client.get_file(remote_path=path1, local_path=path2)
            else:
                print(f"Unknown command: {mode}")
            
            if not success:
                print("[!] Halting due to error.")
                break
            
            i += 3 # Move to the next command
            
    except KeyboardInterrupt:
        print("\n[!] User interrupted.")
    finally:
        # Close the single connection
        client.close()

if __name__ == "__main__":
    main()